"""
Phase 2: Fine-tuned ClinicalBERT / BioBERT Specialty Classifier & Embedding Extractor.

- Specialty scores are DECISION SUPPORT ONLY.
- Embeddings (768-d [CLS] representation) feed Phase 5 multimodal fusion.
"""

from typing import Any, Dict, List
import numpy as np
import torch
import torch.nn as nn
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from torch.utils.data import DataLoader, Dataset
from transformers import AutoModel, AutoTokenizer

from medcollab.config import ID_TO_SPECIALTY
from medcollab.utils.framing import format_specialty_ranking, wrap_decision_support_response


class ClinicalTextDataset(Dataset):
    def __init__(self, texts: List[str], labels: List[int], tokenizer, max_length: int = 256):
        self.encodings = tokenizer(
            texts,
            truncation=True,
            padding="max_length",
            max_length=max_length,
            return_tensors="pt",
        )
        self.labels = torch.tensor(labels, dtype=torch.long)

    def __len__(self) -> int:
        return len(self.labels)

    def __getitem__(self, idx: int) -> Dict[str, torch.Tensor]:
        return {
            "input_ids": self.encodings["input_ids"][idx],
            "attention_mask": self.encodings["attention_mask"][idx],
            "labels": self.labels[idx],
        }


class ClinicalTextBranch(nn.Module):
    """Pretrained ClinicalBERT/BioBERT backbone with a specialty classification head."""

    def __init__(
        self,
        model_name: str = "emilyalsentzer/Bio_ClinicalBERT",
        num_classes: int = 7,
    ):
        super().__init__()
        self.backbone = AutoModel.from_pretrained(model_name)
        hidden_size = self.backbone.config.hidden_size
        self.classifier = nn.Sequential(
            nn.Dropout(0.2),
            nn.Linear(hidden_size, num_classes),
        )

    def forward(
        self,
        input_ids: torch.Tensor,
        attention_mask: torch.Tensor,
    ) -> Dict[str, torch.Tensor]:
        outputs = self.backbone(input_ids=input_ids, attention_mask=attention_mask)
        cls_emb = outputs.last_hidden_state[:, 0, :]
        logits = self.classifier(cls_emb)
        return {"logits": logits, "embedding": cls_emb}


def train_and_evaluate_text_branch(
    texts: List[str],
    labels: List[int],
    model_name: str = "emilyalsentzer/Bio_ClinicalBERT",
    epochs: int = 3,
    batch_size: int = 8,
    lr: float = 2e-5,
) -> Dict[str, Any]:
    """Fine-tune ClinicalBERT on MTSamples and evaluate on a held-out split."""
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    tokenizer = AutoTokenizer.from_pretrained(model_name)

    X_train, X_test, y_train, y_test = train_test_split(
        texts, labels, test_size=0.2, random_state=42, stratify=labels
    )

    train_ds = ClinicalTextDataset(X_train, y_train, tokenizer)
    test_ds = ClinicalTextDataset(X_test, y_test, tokenizer)
    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True)
    test_loader = DataLoader(test_ds, batch_size=batch_size, shuffle=False)

    model = ClinicalTextBranch(model_name=model_name, num_classes=len(ID_TO_SPECIALTY)).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr)
    criterion = nn.CrossEntropyLoss()

    model.train()
    for _ in range(epochs):
        for batch in train_loader:
            optimizer.zero_grad()
            out = model(
                batch["input_ids"].to(device),
                batch["attention_mask"].to(device),
            )
            loss = criterion(out["logits"], batch["labels"].to(device))
            loss.backward()
            optimizer.step()

    model.eval()
    all_preds, all_true = [], []
    with torch.no_grad():
        for batch in test_loader:
            out = model(
                batch["input_ids"].to(device),
                batch["attention_mask"].to(device),
            )
            preds = torch.argmax(out["logits"], dim=-1).cpu().tolist()
            all_preds.extend(preds)
            all_true.extend(batch["labels"].tolist())

    return {
        "model": model,
        "tokenizer": tokenizer,
        "held_out_accuracy": round(float(accuracy_score(all_true, all_preds)), 4),
        "held_out_macro_f1": round(float(f1_score(all_true, all_preds, average="macro")), 4),
        "train_samples": len(X_train),
        "test_samples": len(X_test),
    }


def predict_text_specialty(
    model: ClinicalTextBranch,
    tokenizer,
    text: str,
    top_k: int = 3,
) -> Dict[str, Any]:
    """[DECISION SUPPORT OUTPUT] Rank specialties from clinical text."""
    device = next(model.parameters()).device
    enc = tokenizer(text, truncation=True, padding="max_length", max_length=256, return_tensors="pt")
    model.eval()
    with torch.no_grad():
        out = model(enc["input_ids"].to(device), enc["attention_mask"].to(device))
        probs = torch.softmax(out["logits"], dim=-1)[0].cpu().tolist()
        emb = out["embedding"][0].cpu().numpy()

    rankings = format_specialty_ranking(
        probs,
        [ID_TO_SPECIALTY[i] for i in range(len(ID_TO_SPECIALTY))],
        top_k=top_k,
    )
    return wrap_decision_support_response({
        "specialty_rankings": rankings,
        "embedding_shape": list(emb.shape),
    })

