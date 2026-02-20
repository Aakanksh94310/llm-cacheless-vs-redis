from pydantic import BaseModel


class ChatRequest(BaseModel):
    conversation_id: str | None = None
    user_id: str | None = None
    message: str
    top_k: int = 5
    mode: str | None = None


class ChatResponse(BaseModel):
    conversation_id: str
    request_id: str
    answer: str
    sources: list[dict]
    metrics: dict
