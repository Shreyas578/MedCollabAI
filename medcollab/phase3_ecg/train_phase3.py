"""
Runnable Phase 3 Training & Evaluation Script (Streamed PTB-XL / MIT-BIH + 1D-ResNet).

Usage:
    python -m medcollab.phase3_ecg.train_phase3
"""

import json
import numpy as np
import torch
import torch.nn as nn
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from torch.utils.data import DataLoader, TensorDataset

from medcollab.config import ARTIFACT_CACHE_DIR
from medcollab.phase3_ecg.ecg_stream import stream_mitbih_backup
from medcollab.phase3_ecg.resnet1d import ECGResNet1D


def main() -> None:
    print("=== Phase 3: ECG Branch (1D-ResNet on Streamed PhysioNet ECG) ===")
    # Stream a small prototype batch from MIT-BIH (or pass PTB-XL record paths)
    signals, rec_ids = stream_mitbih_backup(["100", "101", "102", "103", "104", "105", "106", "107"])
    # Placeholder binary rhythm-flag labels for prototype pipeline verification
    labels = np.array([0, 0, 1, 0, 1, 1, 0, 1], dtype=np.int64)

    X_train, X_test, y_train, y_test = train_test_split(
        signals, labels, test_size=0.25, random_state=42, stratify=labels
    )

    train_loader = DataLoader(
        TensorDataset(torch.tensor(X_train), torch.tensor(y_train)),
        batch_size=4,
        shuffle=True,
    )
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = ECGResNet1D(in_leads=12, num_flags=2, embedding_dim=128).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3)
    criterion = nn.CrossEntropyLoss()

    model.train()
    for _ in range(5):
        for bx, by in train_loader:
            optimizer.zero_grad()
            out = model(bx.to(device))
            loss = criterion(out["logits"], by.to(device))
            loss.backward()
            optimizer.step()

    model.eval()
    with torch.no_grad():
        out = model(torch.tensor(X_test).to(device))
        preds = torch.argmax(out["logits"], dim=-1).cpu().numpy()

    metrics = {
        "held_out_accuracy": round(float(accuracy_score(y_test, preds)), 4),
        "held_out_macro_f1": round(float(f1_score(y_test, preds, average="macro")), 4),
        "embedding_dim": int(out["embedding"].shape[1]),
        "note": "Prototype streamed 8 records; scale record_paths to full PTB-XL metadata for production training.",
    }
    print(json.dumps(metrics, indent=2))

    out_path = ARTIFACT_CACHE_DIR / "phase3_ecg_resnet1d.pt"
    torch.save(model.state_dict(), out_path)
    print(f"\nSaved Phase 3 model weights to: {out_path}")


if __name__ == "__main__":
    main()

