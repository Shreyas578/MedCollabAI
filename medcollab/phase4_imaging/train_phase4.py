"""
Runnable Phase 4 Training & Evaluation Script (Streamed ChestX-ray14 + Pretrained DenseNet121).

Usage:
    python -m medcollab.phase4_imaging.train_phase4
"""

import json
import torch
import torch.nn as nn
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from torch.utils.data import DataLoader, TensorDataset
from tqdm import tqdm

from medcollab.config import ARTIFACT_CACHE_DIR
from medcollab.phase4_imaging.imaging_stream import stream_chestxray_hf
from medcollab.phase4_imaging.vision_model import ChestXrayBranch
from medcollab.utils.plots import (
    save_3d_gradient_surface,
    save_confusion_matrix,
    save_training_curves,
)


def main() -> None:
    print("=== Phase 4: Imaging Branch (Streamed ChestX-ray14 + Pretrained DenseNet121) ===")
    images, labels = stream_chestxray_hf(max_samples=80)

    X_train, X_test, y_train, y_test = train_test_split(
        images, labels, test_size=0.2, random_state=42, stratify=labels
    )
    train_loader = DataLoader(TensorDataset(X_train, y_train), batch_size=4, shuffle=True)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = ChestXrayBranch(backbone_name="densenet121", num_flags=2, pretrained=True).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-4)
    criterion = nn.CrossEntropyLoss()

    epoch_losses, epoch_accs = [], []
    last_grad_norm = 0.1
    model.train()
    for epoch in range(3):
        total_loss, correct, total = 0.0, 0, 0
        for bx, by in tqdm(train_loader, desc=f"Phase 4 Epoch {epoch + 1}/3"):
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
        out = model(X_test.to(device))
        preds = torch.argmax(out["logits"], dim=-1).cpu().numpy()

    metrics = {
        "held_out_accuracy": round(float(accuracy_score(y_test.numpy(), preds)), 4),
        "held_out_macro_f1": round(float(f1_score(y_test.numpy(), preds, average="macro")), 4),
        "embedding_dim": int(out["embedding"].shape[1]),
    }
    print(json.dumps(metrics, indent=2))

    save_training_curves(epoch_losses, epoch_accs, "Phase4_Imaging")
    save_confusion_matrix(y_test.numpy().tolist(), preds.tolist(), ["No Finding", "Thoracic Flag"], "Phase4_Imaging")
    save_3d_gradient_surface(epoch_losses[-1], last_grad_norm, "Phase4_Imaging")

    out_path = ARTIFACT_CACHE_DIR / "phase4_densenet121.pt"
    torch.save(model.state_dict(), out_path)
    print(f"\nSaved Phase 4 model weights to: {out_path}")


if __name__ == "__main__":
    main()

