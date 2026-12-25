"""Refuse to publish changes under protected paths."""
from __future__ import annotations

import posixpath


def _is_protected(rel: str, protected: tuple[str, ...]) -> bool:
    rel = posixpath.normpath(rel)
    for p in protected:
        if p.endswith("/"):
            if rel == p.rstrip("/") or rel.startswith(p):
                return True
        elif rel == p:
            return True
    return False


def forbidden_changes(changed: list[str], protected: tuple[str, ...]) -> list[str]:
    return [c for c in changed if _is_protected(c, protected)]
