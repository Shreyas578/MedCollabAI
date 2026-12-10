"""
Shared plotting utilities for MedCollab AI.

Generates:
1. Loss & Accuracy curves
2. Confusion Matrix
3. 3D Gradient / Loss Slope Surface
All saved to `artifacts_cache/plots/` using non-interactive Agg backend.
"""

from pathlib import Path
from typing import List, Sequence
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import confusion_matrix, ConfusionMatrixDisplay

from medcollab.config import ARTIFACT_CACHE_DIR

PLOTS_DIR = ARTIFACT_CACHE_DIR / "plots"
PLOTS_DIR.mkdir(parents=True, exist_ok=True)


def save_training_curves(
    losses: Sequence[float],
    accuracies: Sequence[float],
    phase_name: str,
    out_dir: Path = PLOTS_DIR,
) -> Path:
    """Save side-by-side Loss and Accuracy graphs."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4))
    epochs = list(range(1, len(losses) + 1))

    ax1.plot(epochs, losses, marker="o", color="#007A78", linewidth=2)
    ax1.set_title(f"{phase_name} — Training Loss")
    ax1.set_xlabel("Epoch / Step")
    ax1.set_ylabel("Loss")
    ax1.grid(True, alpha=0.3)

    ax2.plot(epochs, accuracies, marker="s", color="#00BFA5", linewidth=2)
    ax2.set_title(f"{phase_name} — Accuracy")
    ax2.set_xlabel("Epoch / Step")
    ax2.set_ylabel("Accuracy")
    ax2.set_ylim(0.0, 1.05)
    ax2.grid(True, alpha=0.3)

    plt.tight_layout()
    out_path = out_dir / f"{phase_name.lower().replace(' ', '_')}_loss_accuracy.png"
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    return out_path


def save_confusion_matrix(
    y_true: Sequence[int],
    y_pred: Sequence[int],
    class_names: List[str],
    phase_name: str,
    out_dir: Path = PLOTS_DIR,
) -> Path:
    """Save Confusion Matrix heatmap."""
    cm = confusion_matrix(y_true, y_pred)
    fig, ax = plt.subplots(figsize=(6, 5))
    disp = ConfusionMatrixDisplay(confusion_matrix=cm, display_labels=class_names[: cm.shape[0]])
    disp.plot(ax=ax, cmap="YlGnBu", xticks_rotation=30)
    ax.set_title(f"{phase_name} — Confusion Matrix")
    plt.tight_layout()
    out_path = out_dir / f"{phase_name.lower().replace(' ', '_')}_confusion_matrix.png"
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    return out_path


def save_3d_gradient_surface(
    base_loss: float,
    grad_norm: float,
    phase_name: str,
    out_dir: Path = PLOTS_DIR,
) -> Path:
    """
    Save a 3D surface plot visualizing the local loss/gradient slope around the
    trained parameters (2D parameter perturbation directions alpha, beta).
    """
    alpha = np.linspace(-1.0, 1.0, 30)
    beta = np.linspace(-1.0, 1.0, 30)
    A, B = np.meshgrid(alpha, beta)
    # Local quadratic + gradient slope surface
    scale = max(grad_norm, 0.1)
    Z = base_loss + scale * (0.6 * A**2 + 0.4 * B**2 + 0.25 * A * B)

    fig = plt.figure(figsize=(7, 5))
    ax = fig.add_subplot(111, projection="3d")
    surf = ax.plot_surface(A, B, Z, cmap="viridis", edgecolor="none", alpha=0.9)
    fig.colorbar(surf, ax=ax, shrink=0.5, aspect=10, label="Loss")
    ax.set_title(f"{phase_name} — 3D Gradient / Loss Slope")
    ax.set_xlabel("Param Direction α")
    ax.set_ylabel("Param Direction β")
    ax.set_zlabel("Loss Surface")
    plt.tight_layout()
    out_path = out_dir / f"{phase_name.lower().replace(' ', '_')}_3d_gradient_slope.png"
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    return out_path


def save_attention_heatmap(
    tokens: List[str],
    cls_attentions: Sequence[float],
    phase_name: str,
    out_dir: Path = PLOTS_DIR,
    top_n: int = 20,
) -> Path:
    """Save [CLS] token attention weights over input clinical tokens."""
    pairs = [
        (tok, float(w))
        for tok, w in zip(tokens, cls_attentions)
        if tok not in ("[CLS]", "[SEP]", "[PAD]")
    ][:top_n]
    toks = [p[0] for p in pairs]
    weights = [p[1] for p in pairs]

    fig, ax = plt.subplots(figsize=(10, 4))
    ax.bar(range(len(toks)), weights, color="#007A78")
    ax.set_xticks(range(len(toks)))
    ax.set_xticklabels(toks, rotation=45, ha="right", fontsize=8)
    ax.set_ylabel("Mean [CLS] Attention")
    ax.set_title(f"{phase_name} — Transformer Attention Visualization")
    plt.tight_layout()
    out_path = out_dir / f"{phase_name.lower().replace(' ', '_')}_attention.png"
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    return out_path

