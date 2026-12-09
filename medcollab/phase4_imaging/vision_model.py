"""
Phase 4: Pretrained DenseNet121 / ViT (timm) Fine-Tuning for Chest X-Ray Support.

- Never trains vision backbones from scratch.
- Outputs 1024-d L2-normalized image embeddings for Phase 5 fusion + finding flags (DECISION SUPPORT ONLY).
"""

from typing import Dict
import timm
import torch
import torch.nn as nn
import torch.nn.functional as F


class ChestXrayBranch(nn.Module):
    """Pretrained DenseNet121 (or ViT) backbone with a thoracic finding flag head."""

    def __init__(
        self,
        backbone_name: str = "densenet121",
        num_flags: int = 2,
        pretrained: bool = True,
    ):
        super().__init__()
        self.backbone = timm.create_model(
            backbone_name,
            pretrained=pretrained,
            num_classes=0,  # Return pooled feature embedding
        )
        feat_dim = self.backbone.num_features
        self.flag_head = nn.Sequential(
            nn.Dropout(0.2),
            nn.Linear(feat_dim, num_flags),
        )

    def forward(self, x: torch.Tensor) -> Dict[str, torch.Tensor]:
        emb = self.backbone(x)
        emb_norm = F.normalize(emb, p=2, dim=-1)
        logits = self.flag_head(emb)
        return {"logits": logits, "embedding": emb_norm}

