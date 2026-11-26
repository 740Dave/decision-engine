"""Identifier validation shared by the store, inbox and round-trip.

``instance_id`` names the sender of a DSD and becomes a directory name, so separators and traversal are
refused.
"""

from __future__ import annotations

MAX_INSTANCE_ID_LEN = 255


def validate_instance_id(instance_id: str) -> None:
    if not isinstance(instance_id, str) or not instance_id:
        raise ValueError("instance_id must be a non-empty string")
    if instance_id in (".", "..") or "/" in instance_id or "\\" in instance_id or "\0" in instance_id:
        raise ValueError(f"unsafe instance_id: {instance_id!r}")
    if len(instance_id) > MAX_INSTANCE_ID_LEN:
        raise ValueError(f"instance_id too long: {len(instance_id)} > {MAX_INSTANCE_ID_LEN} chars")


def ensure_contained(root: str, target: str) -> str:
    """Refuse a write whose REAL path escapes *root* (a symlink-target guard). Returns the resolved target;
    raises ``ValueError`` otherwise. Non-existent leaf components are fine."""
    import os

    real_root = os.path.realpath(root)
    real_target = os.path.realpath(target)
    if real_target != real_root and not real_target.startswith(real_root.rstrip(os.sep) + os.sep):
        raise ValueError(f"path escapes the root: {target!r} resolves outside {root!r}")
    return real_target
