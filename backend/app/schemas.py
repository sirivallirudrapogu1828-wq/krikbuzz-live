from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, EmailStr, Field, field_validator


# ---- Auth ----
class SignupRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=60)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)
    # Intentionally ignore any client-supplied role — public signup ALWAYS creates "fan"

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        cleaned = " ".join(v.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Name must be at least 2 characters")
        return cleaned


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class UserPublic(BaseModel):
    id: str
    name: str
    email: str
    role: Literal["fan", "admin"]


class AuthResponse(BaseModel):
    token: str
    user: UserPublic


# ---- Predictions ----
PredictionBucket = Literal["0-5", "6-10", "11+"]


class PredictionRequest(BaseModel):
    innings: int = Field(..., ge=1, le=2)
    over: int = Field(..., ge=1, le=50)
    bucket: PredictionBucket


# ---- Chat ----
class ChatMessageRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=400)

    @field_validator("text")
    @classmethod
    def clean_text(cls, v: str) -> str:
        cleaned = " ".join(v.strip().split())
        if not cleaned:
            raise ValueError("Message cannot be empty")
        return cleaned


# ---- AI Ask the Match ----
class AskRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=300)

    @field_validator("question")
    @classmethod
    def clean_question(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("Question is too short")
        return cleaned


class AskResponse(BaseModel):
    answer: str
    grounded: bool = True
    provider: str = "gemini"
    stats_used: Optional[Dict[str, Any]] = None


# ---- Simulator ----
class SimulateRequest(BaseModel):
    action: Literal["step", "start", "pause", "reset"] = "step"
    count: int = Field(default=1, ge=1, le=12)
    interval_seconds: Optional[float] = Field(default=None, ge=0.5, le=10.0)


# ---- Generic ----
class BallsResponse(BaseModel):
    balls: List[Dict[str, Any]]
