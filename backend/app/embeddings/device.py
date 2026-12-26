"""Compute device selection. PyTorch is imported when a model is needed, not at the start."""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def resolve_device(requested: str) -> str:
    """Pick the device. Asking for CUDA without having it falls back to CPU with a warning."""
    if requested == "cpu":
        return "cpu"
    import torch

    if torch.cuda.is_available():
        return "cuda"
    if requested == "cuda":
        logger.warning("CUDA was requested but is not available; using the CPU instead")
    return "cpu"


def configure_threads(count: int) -> None:
    if count > 0:
        import torch

        torch.set_num_threads(count)
