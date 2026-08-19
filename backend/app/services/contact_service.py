import uuid
from typing import List
from datetime import datetime, timezone
from fastapi import HTTPException
from app.database import get_database
from app.schemas.contact import ContactCreate, ContactUpdate

class ContactService:
    @staticmethod
    async def get_contacts(user_id: str) -> List[dict]:
        db = get_database()
        cursor = db.emergency_contacts.find({"user_id": user_id})
        contacts = await cursor.to_list(length=100)
        for contact in contacts:
            contact["id"] = str(contact["_id"])
        return contacts

    @staticmethod
    async def create_contact(user_id: str, contact_data: ContactCreate) -> dict:
        db = get_database()
        now = datetime.now(timezone.utc)
        new_contact = {
            "_id": str(uuid.uuid4()),
            "user_id": user_id,
            "name": contact_data.name,
            "phone": contact_data.phone,
            "relationship": contact_data.relationship,
            "created_at": now,
            "updated_at": now
        }
        await db.emergency_contacts.insert_one(new_contact)
        new_contact["id"] = new_contact["_id"]
        return new_contact

    @staticmethod
    async def update_contact(user_id: str, contact_id: str, contact_data: ContactUpdate) -> dict:
        db = get_database()
        
        # Verify ownership
        existing = await db.emergency_contacts.find_one({"_id": contact_id})
        if not existing:
            raise HTTPException(status_code=404, detail="Contact not found")
        if existing["user_id"] != user_id:
            raise HTTPException(status_code=403, detail="Not authorized to update this contact")

        if hasattr(contact_data, "model_dump"):
            update_data = {k: v for k, v in contact_data.model_dump().items() if v is not None}
        else:
            update_data = {k: v for k, v in contact_data.dict().items() if v is not None}

        if not update_data:
            return {**existing, "id": str(existing["_id"])}

        update_data["updated_at"] = datetime.now(timezone.utc)
        
        await db.emergency_contacts.update_one({"_id": contact_id}, {"$set": update_data})
        updated = await db.emergency_contacts.find_one({"_id": contact_id})
        updated["id"] = str(updated["_id"])
        return updated

    @staticmethod
    async def delete_contact(user_id: str, contact_id: str):
        db = get_database()
        
        # Verify ownership
        existing = await db.emergency_contacts.find_one({"_id": contact_id})
        if not existing:
            raise HTTPException(status_code=404, detail="Contact not found")
        if existing["user_id"] != user_id:
            raise HTTPException(status_code=403, detail="Not authorized to delete this contact")
            
        await db.emergency_contacts.delete_one({"_id": contact_id})
        return {"detail": "Contact deleted"}
