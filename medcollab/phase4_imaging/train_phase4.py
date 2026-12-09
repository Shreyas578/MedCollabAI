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

from medcollab.config import ARTIFACT_CACHE_DIR
from medcollab.phase4_imaging.imaging_stream import stream_chestxray_hf
from medcollab.phase4_imaging.vision_model import ChestXrayBranch


def main() -> None:
    print("=== Phase 4: Imaging Branch (Streamed ChestX-ray14 + Pretrained DenseNet121) ===")
    images, labels = stream_chestxray_hf(max_samples=120)

    X_train, X_test, y_train, y_test = train_test_split(
        images, labels, test_size=0.2, random_state=42, stratify=labels
    )
    train_loader = DataLoader(TensorDataset(X_train, y_train), batch_size=8, shuffle=True)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = ChestXrayBranch(backbone_name="densenet121", num_flags=2, pretrained=True).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-4)
    criterion = nn.CrossEntropyLoss()

    model.train()
    for _ in range(2):
        for bx, by in train_loader:
            optimizer.zero_grad()
            out = model(bx.to(device))
            loss = criterion(out["logits"], by.to(device))
            loss.backward()
            optimizer.step()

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

    out_path = ARTIFACT_CACHE_DIR / "phase4_densenet121.pt"
    torch.save(model.state_dict(), out_path)
    print(f"\nSaved Phase 4 model weights to: {out_path}")


if __name__ == "__main__":
    main()

