from pydantic import BaseModel, Field
from datetime import datetime

class ContactCreate(BaseModel):
    name: str = Field(..., min_length=2)
    phone: str = Field(..., min_length=5)
    relationship: str = Field(..., min_length=2)

class ContactUpdate(BaseModel):
    name: str | None = None
    phone: str | None = None
    relationship: str | None = None

class ContactResponse(BaseModel):
    id: str
    user_id: str
    name: str
    phone: str
    relationship: str
    created_at: datetime
    updated_at: datetime
