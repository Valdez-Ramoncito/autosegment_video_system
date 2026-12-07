from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional


@dataclass
class QueueItem:
    path: Path
    status: str = "pending"
    message: str = ""
    clip_count: int = 0


@dataclass
class JobQueue:
    items: List[QueueItem] = field(default_factory=list)

    def add(self, path: Path) -> None:
        path = Path(path)
        for item in self.items:
            if item.path.resolve() == path.resolve():
                return
        self.items.append(QueueItem(path=path))

    def clear(self) -> None:
        self.items.clear()

    def pending(self) -> List[QueueItem]:
        return [i for i in self.items if i.status == "pending"]

    def mark(self, path: Path, status: str, message: str = "", clip_count: int = 0) -> None:
        for item in self.items:
            if item.path.resolve() == path.resolve():
                item.status = status
                item.message = message
                item.clip_count = clip_count
                return