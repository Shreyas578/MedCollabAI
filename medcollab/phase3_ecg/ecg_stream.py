"""
ECG Signal Streamer for Phase 3.

Streams 12-lead ECG records directly from PhysioNet's remote PNDB path using
`wfdb.rdrecord(..., pn_dir=...)` — NEVER bulk-downloads the full PTB-XL or MIT-BIH archive.
"""

from typing import List, Tuple
import numpy as np
import wfdb


def stream_ptbxl_records(
    record_paths: List[str],
    pn_dir: str = "ptb-xl/1.0.3",
    target_length: int = 1000,
) -> np.ndarray:
    """
    Stream 12-lead ECG signals from PTB-XL on PhysioNet.
    Returns tensor of shape (N, 12, target_length).
    """
    signals: List[np.ndarray] = []
    for rec_path in record_paths:
        record = wfdb.rdrecord(rec_path, pn_dir=pn_dir)
        sig = record.p_signal.T  # (leads, samples)
        if sig.shape[0] < 12:
            pad_leads = np.zeros((12 - sig.shape[0], sig.shape[1]), dtype=np.float32)
            sig = np.vstack([sig, pad_leads])
        sig = sig[:12, :target_length]
        if sig.shape[1] < target_length:
            sig = np.pad(sig, ((0, 0), (0, target_length - sig.shape[1])), mode="constant")
        # Per-lead z-score normalization
        mean = sig.mean(axis=1, keepdims=True)
        std = sig.std(axis=1, keepdims=True) + 1e-6
        signals.append(((sig - mean) / std).astype(np.float32))
    return np.stack(signals, axis=0)


def stream_mitbih_backup(
    record_ids: List[str] = ["100", "101", "102", "103"],
    target_length: int = 1000,
) -> Tuple[np.ndarray, List[str]]:
    """
    Secondary/backup ECG streamer using MIT-BIH Arrhythmia Database (`pn_dir='mitdb'`).
    Pads 2-lead MIT-BIH signals to 12 channels for architectural compatibility.
    """
    signals = stream_ptbxl_records(record_ids, pn_dir="mitdb", target_length=target_length)
    return signals, record_ids

