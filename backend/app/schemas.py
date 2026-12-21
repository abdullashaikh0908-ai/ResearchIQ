from pydantic import BaseModel, Field, EmailStr
from typing import List, Optional

class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

class ChatRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
class CompareRequest(BaseModel):
    paper_ids: List[str] = Field(min_length=2, max_length=5)
class LiteratureRequest(BaseModel):
    paper_ids: List[str] = Field(min_length=1, max_length=8)
    topic: Optional[str] = ""
