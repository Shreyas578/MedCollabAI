"""
Phase 5: Multimodal Fusion Network.

Combines 4 independent branch embeddings (structured, text, ecg, imaging) using
gated projection into a shared 256-d patient representation, feeding:
1. Specialty ranker head (DECISION SUPPORT)
2. Missing-modality / info-gap head (DECISION SUPPORT)
3. Shared 256-d patient embedding for FAISS similar-case retrieval
"""

from typing import Dict, Optional
import torch
import torch.nn as nn
import torch.nn.functional as F

from medcollab.config import EMBEDDING_DIMS, FUSED_EMBEDDING_DIM, SPECIALTIES


class MultimodalFusionNet(nn.Module):
    """Gated multimodal fusion into a shared 256-d patient representation."""

    def __init__(
        self,
        fused_dim: int = FUSED_EMBEDDING_DIM,
        num_specialties: int = len(SPECIALTIES),
    ):
        super().__init__()
        self.proj_structured = nn.Linear(EMBEDDING_DIMS["structured"], fused_dim)
        self.proj_text = nn.Linear(EMBEDDING_DIMS["text"], fused_dim)
        self.proj_ecg = nn.Linear(EMBEDDING_DIMS["ecg"], fused_dim)
        self.proj_imaging = nn.Linear(EMBEDDING_DIMS["imaging"], fused_dim)

        # Modality attention gates
        self.gate = nn.Linear(fused_dim * 4, 4)
        self.norm = nn.LayerNorm(fused_dim)

        # Downstream heads
        self.specialty_head = nn.Sequential(
            nn.Linear(fused_dim, 128),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(128, num_specialties),
        )
        self.missing_info_head = nn.Sequential(
            nn.Linear(fused_dim, 64),
            nn.ReLU(),
            nn.Linear(64, 4),  # Predicts completeness/confidence per modality
            nn.Sigmoid(),
        )

    def forward(
        self,
        structured_emb: Optional[torch.Tensor] = None,
        text_emb: Optional[torch.Tensor] = None,
        ecg_emb: Optional[torch.Tensor] = None,
        imaging_emb: Optional[torch.Tensor] = None,
    ) -> Dict[str, torch.Tensor]:
        batch_size = next(
            t.shape[0] for t in (structured_emb, text_emb, ecg_emb, imaging_emb) if t is not None
        )
        device = next(
            t.device for t in (structured_emb, text_emb, ecg_emb, imaging_emb) if t is not None
        )

        def _proj(tensor: Optional[torch.Tensor], dim: int, layer: nn.Linear) -> torch.Tensor:
            if tensor is None:
                return torch.zeros(batch_size, FUSED_EMBEDDING_DIM, device=device)
            return F.relu(layer(tensor))

        h_s = _proj(structured_emb, EMBEDDING_DIMS["structured"], self.proj_structured)
        h_t = _proj(text_emb, EMBEDDING_DIMS["text"], self.proj_text)
        h_e = _proj(ecg_emb, EMBEDDING_DIMS["ecg"], self.proj_ecg)
        h_i = _proj(imaging_emb, EMBEDDING_DIMS["imaging"], self.proj_imaging)

        concat = torch.cat([h_s, h_t, h_e, h_i], dim=-1)
        weights = torch.softmax(self.gate(concat), dim=-1)  # (B, 4)

        stacked = torch.stack([h_s, h_t, h_e, h_i], dim=1)  # (B, 4, D)
        fused = torch.sum(stacked * weights.unsqueeze(-1), dim=1)
        fused = F.normalize(self.norm(fused), p=2, dim=-1)

        return {
            "fused_embedding": fused,
            "specialty_logits": self.specialty_head(fused),
            "modality_completeness": self.missing_info_head(fused),
            "modality_weights": weights,
        }

