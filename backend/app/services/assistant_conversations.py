from dataclasses import dataclass, field
from uuid import uuid4

from fastapi import HTTPException

from app.schemas.assistant import AssistantDraftResponse


@dataclass
class Conversation:
    owner_id: int
    messages: list[str] = field(default_factory=list)
    draft: AssistantDraftResponse | None = None


class InMemoryConversationStore:
    """Process-local context boundary until persistent schema approval exists."""

    def __init__(self):
        self._conversations: dict[str, Conversation] = {}

    def create(self, owner_id: int) -> str:
        conversation_id = uuid4().hex
        self._conversations[conversation_id] = Conversation(owner_id=owner_id)
        return conversation_id

    def require(self, conversation_id: str, owner_id: int) -> Conversation:
        conversation = self._conversations.get(conversation_id)
        if conversation is None or conversation.owner_id != owner_id:
            raise HTTPException(status_code=404, detail="Assistant conversation not found")
        return conversation


conversation_store = InMemoryConversationStore()
