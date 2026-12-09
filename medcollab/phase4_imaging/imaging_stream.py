"""
Medical Imaging Streamer for Phase 4.

Primary: NIH ChestX-ray14 streamed via Hugging Face `datasets.load_dataset(..., streaming=True)`.
Fallback: Local Kaggle Chest X-Ray Pneumonia or CheXpert directory (for offline/smaller subsets).
"""

from pathlib import Path
from typing import List, Optional, Tuple
from PIL import Image
import torch
from torchvision import transforms


IMAGING_TRANSFORMS = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
])


def stream_chestxray_hf(
    hf_dataset_name: str = "alkzar90/NIH-Chest-X-ray-dataset",
    max_samples: int = 200,
) -> Tuple[torch.Tensor, torch.Tensor]:
    """
    Stream chest X-ray images from Hugging Face with `streaming=True`.
    Returns (images_tensor, binary_finding_labels).
    """
    from datasets import load_dataset

    stream = load_dataset(hf_dataset_name, "image-classification", split="train", streaming=True)
    imgs: List[torch.Tensor] = []
    labels: List[int] = []

    for row in stream:
        img = row["image"]
        if not isinstance(img, Image.Image):
            continue
        img_rgb = img.convert("RGB")
        imgs.append(IMAGING_TRANSFORMS(img_rgb))
        # Binary flag: 0 = No Finding, 1 = Any thoracic finding flagged
        raw_labels = row.get("labels", [0])
        has_finding = 0 if (raw_labels == [0] or raw_labels == 0) else 1
        labels.append(has_finding)
        if len(imgs) >= max_samples:
            break

    return torch.stack(imgs, dim=0), torch.tensor(labels, dtype=torch.long)


def load_local_pneumonia_subset(
    data_dir: Path,
    max_samples: int = 200,
) -> Tuple[torch.Tensor, torch.Tensor]:
    """
    Fallback loader for local Kaggle Chest X-Ray Pneumonia (`NORMAL/` and `PNEUMONIA/`).
    """
    imgs: List[torch.Tensor] = []
    labels: List[int] = []
    for label_idx, folder_name in [(0, "NORMAL"), (1, "PNEUMONIA")]:
        folder = Path(data_dir) / folder_name
        if not folder.exists():
            continue
        for img_path in list(folder.glob("*.jpeg"))[: max_samples // 2]:
            img_rgb = Image.open(img_path).convert("RGB")
            imgs.append(IMAGING_TRANSFORMS(img_rgb))
            labels.append(label_idx)
    return torch.stack(imgs, dim=0), torch.tensor(labels, dtype=torch.long)

