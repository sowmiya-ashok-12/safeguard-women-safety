from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional

class Contact(BaseModel):
    id: Optional[str] = Field(alias="_id")
    user_id: str
    name: str
    phone: str
    relationship: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
