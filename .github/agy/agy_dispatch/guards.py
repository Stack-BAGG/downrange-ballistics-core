"""Path rules: keep the agent's writes inside the repo and out of protected paths."""
from __future__ import annotations

import posixpath
from urllib.parse import unquote, urlparse

PATH_KEYS = ("path", "file_path", "directory_path", "TargetFile", "output_path",
             "script_path", "ScriptPath", "AbsolutePath")


def _rel(path: str, workspace: str) -> str | None:
    if path.startswith("file://"):
        path = unquote(urlparse(path).path)
    if not posixpath.isabs(path):
        path = posixpath.join(workspace, path)
    path = posixpath.normpath(path)
    ws = posixpath.normpath(workspace)
    if path != ws and not path.startswith(ws + "/"):
        return None
    return posixpath.relpath(path, ws)


def _is_protected(rel: str, protected: tuple[str, ...]) -> bool:
    for p in protected:
        if p.endswith("/"):
            if rel == p.rstrip("/") or rel.startswith(p):
                return True
        elif rel == p:
            return True
    return False


def is_protected_write(args: dict, workspace: str, protected: tuple[str, ...]) -> bool:
    """True when a file-tool call must be denied."""
    paths = [args[k] for k in PATH_KEYS if isinstance(args.get(k), str) and args[k]]
    if not paths:
        return True
    for p in paths:
        rel = _rel(p, workspace)
        if rel is None or _is_protected(rel, protected):
            return True
    return False


def forbidden_changes(changed: list[str], protected: tuple[str, ...]) -> list[str]:
    return [c for c in changed if _is_protected(posixpath.normpath(c), protected)]
