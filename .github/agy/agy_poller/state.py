"""Which comments were handled and when each repo was last polled."""
from __future__ import annotations

import json
import os
from pathlib import Path

MAX_IDS = 500


class State:
    def __init__(self, path: Path, data: dict):
        self.path = Path(path)
        self.data = data

    @classmethod
    def load(cls, path) -> "State":
        path = Path(path)
        try:
            data = json.loads(path.read_text())
        except FileNotFoundError:
            data = {}
        except ValueError:
            path.replace(path.with_name(path.name + ".corrupt"))
            data = {}
        data.setdefault("repos", {})
        return cls(path, data)

    def _repo(self, repo: str) -> dict:
        return self.data["repos"].setdefault(repo, {"last_poll": None, "comments": {}})

    def last_poll(self, repo: str) -> str | None:
        return self._repo(repo)["last_poll"]

    def set_last_poll(self, repo: str, iso: str) -> None:
        self._repo(repo)["last_poll"] = iso

    def seen(self, repo: str, comment_id: int) -> bool:
        return str(comment_id) in self._repo(repo)["comments"]

    def mark(self, repo: str, comment_id: int, outcome: str) -> None:
        comments = self._repo(repo)["comments"]
        comments.pop(str(comment_id), None)
        comments[str(comment_id)] = outcome
        while len(comments) > MAX_IDS:
            comments.pop(next(iter(comments)))

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(self.data, indent=2))
        os.replace(tmp, self.path)
