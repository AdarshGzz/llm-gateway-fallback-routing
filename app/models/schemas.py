
from pydantic import BaseModel, Field
from typing import Literal

class ChatMessage(BaseModel):
    role: Literal["system","user","assistant"]
    content: str


class ChatRequest(BaseModel):
    model:str
    messages: list[ChatMessage] = Field(min_length=1)
    temperature: float = Field(default=0.7, ge=0 ,le=2)
    max_tokens: int = Field(default=512,ge=0)


class TokenUsage(BaseModel):
    input_tokens:int
    output_tokens:int
    total_tokens: int


class ChatResponse(BaseModel):
    provider: str
    model: str
    content: str
    usage: TokenUsage