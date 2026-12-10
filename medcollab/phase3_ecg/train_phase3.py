"""
Runnable Phase 3 Training & Evaluation Script (Streamed MIT-BIH / PTB-XL + 1D-ResNet).

Streams real ECG records and cardiologist beat annotations (`atr`) from PhysioNet
via `wfdb`, slicing each record into 1,000-sample windows for real rhythm-flagging.

Usage:
    python -m medcollab.phase3_ecg.train_phase3
"""

import json
from typing import List, Tuple
import numpy as np
import torch
import torch.nn as nn
import wfdb
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from torch.utils.data import DataLoader, TensorDataset
from tqdm import tqdm

from medcollab.config import ARTIFACT_CACHE_DIR
from medcollab.phase3_ecg.resnet1d import ECGResNet1D
from medcollab.utils.plots import (
    save_3d_gradient_surface,
    save_confusion_matrix,
    save_training_curves,
)

MITBIH_RECORDS = [
    "100", "101", "102", "103", "104", "105", "106", "107", "108", "109",
    "111", "112", "113", "114", "115", "116", "117", "118", "119", "121",
    "122", "123", "124", "200", "201", "202", "203", "205", "207", "208",
    "209", "210", "212", "213", "214", "215", "217", "219", "220", "221",
    "222", "223", "228", "230", "231", "232", "233", "234",
]


def stream_mitbih_windows(
    record_ids: List[str] = MITBIH_RECORDS,
    window_len: int = 1000,
    windows_per_record: int = 50,
) -> Tuple[np.ndarray, np.ndarray]:
    """Stream ECG windows and real cardiologist rhythm labels from PhysioNet MIT-BIH."""
    X_list: List[np.ndarray] = []
    y_list: List[int] = []

    for rec_id in tqdm(record_ids, desc="Streaming MIT-BIH ECGs"):
        try:
            rec = wfdb.rdrecord(rec_id, pn_dir="mitdb", sampto=window_len * windows_per_record)
            ann = wfdb.rdann(rec_id, "atr", pn_dir="mitdb", sampto=window_len * windows_per_record)
        except Exception:
            continue

        sig = rec.p_signal.T  # (leads, samples)
        if sig.shape[0] < 12:
            sig = np.vstack([sig, np.zeros((12 - sig.shape[0], sig.shape[1]), dtype=np.float32)])
        sig = sig[:12]

        for w in range(windows_per_record):
            start = w * window_len
            end = start + window_len
            if end > sig.shape[1]:
                break
            chunk = sig[:, start:end].astype(np.float32)
            mean = chunk.mean(axis=1, keepdims=True)
            std = chunk.std(axis=1, keepdims=True) + 1e-6
            chunk = (chunk - mean) / std

            # Label 1 if any non-normal beat symbol appears in this window, else 0
            in_win = [
                sym for pos, sym in zip(ann.sample, ann.symbol)
                if start <= pos < end and sym not in ("N", "+")
            ]
            X_list.append(chunk)
            y_list.append(1 if len(in_win) > 0 else 0)

    return np.stack(X_list, axis=0), np.array(y_list, dtype=np.int64)


def main() -> None:
    print("=== Phase 3: ECG Branch (1D-ResNet on Streamed PhysioNet MIT-BIH) ===")
    signals, labels = stream_mitbih_windows()
    print(f"Streamed {len(signals)} ECG windows (Normal={int((labels == 0).sum())}, Rhythm Flag={int((labels == 1).sum())})")

    X_train, X_test, y_train, y_test = train_test_split(
        signals, labels, test_size=0.2, random_state=42, stratify=labels
    )

    train_loader = DataLoader(
        TensorDataset(torch.tensor(X_train), torch.tensor(y_train)),
        batch_size=16,
        shuffle=True,
    )
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = ECGResNet1D(in_leads=12, num_flags=2, embedding_dim=128).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3)
    criterion = nn.CrossEntropyLoss()

    epoch_losses, epoch_accs = [], []
    last_grad_norm = 0.1
    model.train()
    for epoch in range(8):
        total_loss, correct, total = 0.0, 0, 0
        for bx, by in tqdm(train_loader, desc=f"Phase 3 Epoch {epoch + 1}/8"):
            optimizer.zero_grad()
            out = model(bx.to(device))
            target = by.to(device)
            loss = criterion(out["logits"], target)
            loss.backward()
            last_grad_norm = float(torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0))
            optimizer.step()
            total_loss += float(loss.item()) * len(target)
            correct += int((torch.argmax(out["logits"], dim=-1) == target).sum().item())
            total += len(target)
        epoch_losses.append(total_loss / max(total, 1))
        epoch_accs.append(correct / max(total, 1))

    model.eval()
    with torch.no_grad():
        out = model(torch.tensor(X_test).to(device))
        preds = torch.argmax(out["logits"], dim=-1).cpu().numpy()

    metrics = {
        "held_out_accuracy": round(float(accuracy_score(y_test, preds)), 4),
        "held_out_macro_f1": round(float(f1_score(y_test, preds, average="macro")), 4),
        "train_windows": int(len(X_train)),
        "test_windows": int(len(X_test)),
        "embedding_dim": int(out["embedding"].shape[1]),
    }
    print(json.dumps(metrics, indent=2))

    save_training_curves(epoch_losses, epoch_accs, "Phase3_ECG")
    save_confusion_matrix(y_test.tolist(), preds.tolist(), ["Normal", "Rhythm Flag"], "Phase3_ECG")
    save_3d_gradient_surface(epoch_losses[-1], last_grad_norm, "Phase3_ECG")

    out_path = ARTIFACT_CACHE_DIR / "phase3_ecg_resnet1d.pt"
    torch.save(model.state_dict(), out_path)
    print(f"\nSaved Phase 3 model weights to: {out_path}")


if __name__ == "__main__":
    main()
