"""
Phase 3: Custom 1D-ResNet for 12-lead ECG representation and rhythm-flagging.

- Rhythm/abnormality flags are DECISION SUPPORT ONLY (never an autonomous diagnosis).
- Outputs a 128-d L2-normalized ECG embedding for Phase 5 multimodal fusion.
"""

from typing import Dict
import torch
import torch.nn as nn
import torch.nn.functional as F


class ResidualBlock1D(nn.Module):
    def __init__(self, in_channels: int, out_channels: int, stride: int = 1):
        super().__init__()
        self.conv1 = nn.Conv1d(in_channels, out_channels, kernel_size=7, stride=stride, padding=3, bias=False)
        self.bn1 = nn.BatchNorm1d(out_channels)
        self.conv2 = nn.Conv1d(out_channels, out_channels, kernel_size=7, stride=1, padding=3, bias=False)
        self.bn2 = nn.BatchNorm1d(out_channels)
        self.shortcut = nn.Sequential()
        if stride != 1 or in_channels != out_channels:
            self.shortcut = nn.Sequential(
                nn.Conv1d(in_channels, out_channels, kernel_size=1, stride=stride, bias=False),
                nn.BatchNorm1d(out_channels),
            )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        out = F.relu(self.bn1(self.conv1(x)))
        out = self.bn2(self.conv2(out))
        out += self.shortcut(x)
        return F.relu(out)


class ECGResNet1D(nn.Module):
    """1D-ResNet producing a 128-d ECG embedding and rhythm-flag logits."""

    def __init__(self, in_leads: int = 12, num_flags: int = 5, embedding_dim: int = 128):
        super().__init__()
        self.stem = nn.Sequential(
            nn.Conv1d(in_leads, 32, kernel_size=7, stride=2, padding=3, bias=False),
            nn.BatchNorm1d(32),
            nn.ReLU(),
        )
        self.layer1 = ResidualBlock1D(32, 64, stride=2)
        self.layer2 = ResidualBlock1D(64, 128, stride=2)
        self.layer3 = ResidualBlock1D(128, embedding_dim, stride=2)
        self.pool = nn.AdaptiveAvgPool1d(1)
        self.flag_head = nn.Linear(embedding_dim, num_flags)

    def forward(self, x: torch.Tensor) -> Dict[str, torch.Tensor]:
        h = self.stem(x)
        h = self.layer1(h)
        h = self.layer2(h)
        h = self.layer3(h)
        emb = self.pool(h).squeeze(-1)
        emb_norm = F.normalize(emb, p=2, dim=-1)
        logits = self.flag_head(emb)
        return {"logits": logits, "embedding": emb_norm}

