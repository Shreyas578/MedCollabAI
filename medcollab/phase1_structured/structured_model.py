"""
Phase 1: XGBoost Specialty Ranker + SHAP Explainability + Structured Embedding.

- Model predictions are framed strictly as ranked specialty suggestions (DECISION SUPPORT).
- SHAP values provide feature-level explanations (EXPLANATION ONLY).
"""

from typing import Any, Dict, List, Tuple
import numpy as np
import pandas as pd
import shap
import xgboost as xgb
from sklearn.metrics import accuracy_score, f1_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder

from medcollab.config import EMBEDDING_DIMS, ID_TO_SPECIALTY
from medcollab.utils.framing import format_specialty_ranking, wrap_decision_support_response


class StructuredSpecialtyRanker:
    """XGBoost-based structured EHR specialty ranker with SHAP explainability."""

    def __init__(self, random_state: int = 42):
        self.random_state = random_state
        self.label_encoder = LabelEncoder()
        self.model: xgb.XGBClassifier | None = None
        self.explainer: shap.TreeExplainer | None = None
        self.feature_names: List[str] = []
        # Fixed random projection from leaf/prob space to 64-d structured embedding
        self._proj_matrix: np.ndarray | None = None

    def fit_and_evaluate(
        self,
        X: pd.DataFrame,
        y: pd.Series,
        test_size: float = 0.2,
    ) -> Dict[str, Any]:
        """Train XGBoost on structured EHR features and evaluate on a held-out split."""
        self.feature_names = list(X.columns)
        y_enc = self.label_encoder.fit_transform(y)

        X_train, X_test, y_train, y_test = train_test_split(
            X,
            y_enc,
            test_size=test_size,
            random_state=self.random_state,
            stratify=y_enc,
        )

        num_classes = len(self.label_encoder.classes_)
        self.model = xgb.XGBClassifier(
            n_estimators=100,
            max_depth=5,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            objective="multi:softprob" if num_classes > 2 else "binary:logistic",
            eval_metric=["mlogloss", "merror"] if num_classes > 2 else ["logloss", "error"],
            random_state=self.random_state,
            n_jobs=-1,
        )
        self.model.fit(X_train, y_train, eval_set=[(X_test, y_test)], verbose=False)
        self.explainer = shap.TreeExplainer(self.model)

        evals = self.model.evals_result().get("validation_0", {})
        loss_key = "mlogloss" if "mlogloss" in evals else "logloss"
        err_key = "merror" if "merror" in evals else "error"
        losses = evals.get(loss_key, [0.5])
        accuracies = [1.0 - e for e in evals.get(err_key, [0.5])]

        probs = self.model.predict_proba(X_test)
        preds = np.argmax(probs, axis=1)

        acc = float(accuracy_score(y_test, preds))
        macro_f1 = float(f1_score(y_test, preds, average="macro"))
        try:
            auroc = float(roc_auc_score(y_test, probs, multi_class="ovr", average="macro"))
        except ValueError:
            auroc = float("nan")

        rng = np.random.default_rng(self.random_state)
        self._proj_matrix = rng.normal(
            0, 1.0 / np.sqrt(EMBEDDING_DIMS["structured"]),
            size=(len(self.feature_names) + num_classes, EMBEDDING_DIMS["structured"]),
        )

        return {
            "held_out_accuracy": round(acc, 4),
            "held_out_macro_f1": round(macro_f1, 4),
            "held_out_macro_auroc": round(auroc, 4) if not np.isnan(auroc) else None,
            "train_samples": int(len(X_train)),
            "test_samples": int(len(X_test)),
            "classes_trained": [
                ID_TO_SPECIALTY[int(c)] for c in self.label_encoder.classes_
            ],
            "losses": losses,
            "accuracies": accuracies,
            "y_test": y_test.tolist(),
            "y_pred": preds.tolist(),
        }

    def predict_with_explanation(self, record: pd.DataFrame, top_k: int = 3) -> Dict[str, Any]:
        """
        [DECISION SUPPORT + EXPLANATION ONLY]
        Return ranked specialty suggestions and top SHAP feature attributions.
        """
        if self.model is None or self.explainer is None:
            raise RuntimeError("Model must be trained before calling predict_with_explanation.")

        probs = self.model.predict_proba(record)[0]
        specialty_names = [ID_TO_SPECIALTY[int(c)] for c in self.label_encoder.classes_]
        rankings = format_specialty_ranking(probs.tolist(), specialty_names, top_k=top_k)

        shap_vals = self.explainer.shap_values(record)
        top_class_idx = int(np.argmax(probs))
        if isinstance(shap_vals, list):
            class_shap = shap_vals[top_class_idx][0]
        elif shap_vals.ndim == 3:
            class_shap = shap_vals[0, :, top_class_idx]
        else:
            class_shap = shap_vals[0]

        feature_impacts = sorted(
            zip(self.feature_names, class_shap.tolist()),
            key=lambda x: abs(x[1]),
            reverse=True,
        )[:5]

        return wrap_decision_support_response({
            "specialty_rankings": rankings,
            "shap_explanation": [
                {
                    "feature": feat,
                    "shap_contribution": round(val, 4),
                    "note": "Explanation only — statistical contribution to specialty ranking",
                }
                for feat, val in feature_impacts
            ],
        })

    def get_embedding(self, X: pd.DataFrame) -> np.ndarray:
        """
        Produce a 64-d structured patient embedding for Phase 5 multimodal fusion.
        """
        if self.model is None or self._proj_matrix is None:
            raise RuntimeError("Model must be trained before extracting embeddings.")

        X_filled = X[self.feature_names].fillna(0.0).to_numpy(dtype=np.float32)
        probs = self.model.predict_proba(X[self.feature_names]).astype(np.float32)
        concat = np.hstack([X_filled, probs])
        emb = concat @ self._proj_matrix
        norms = np.linalg.norm(emb, axis=1, keepdims=True) + 1e-8
        return (emb / norms).astype(np.float32)

