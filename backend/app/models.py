
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class Paste:
    id: UUID
    content: str
    created_at_ms: int
    expires_at_ms: int | None
    remaining_views: int | None
