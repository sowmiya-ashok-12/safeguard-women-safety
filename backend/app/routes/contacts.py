from typing import List
from fastapi import APIRouter, Depends, HTTPException
from app.schemas.contact import ContactCreate, ContactUpdate, ContactResponse
from app.services.contact_service import ContactService
from app.dependencies import get_current_user

router = APIRouter(prefix="/contacts", tags=["contacts"])

@router.get("", response_model=List[ContactResponse])
async def get_contacts(current_user: dict = Depends(get_current_user)):
    return await ContactService.get_contacts(current_user["id"])

@router.post("", response_model=ContactResponse, status_code=201)
async def create_contact(contact: ContactCreate, current_user: dict = Depends(get_current_user)):
    return await ContactService.create_contact(current_user["id"], contact)

@router.put("/{contact_id}", response_model=ContactResponse)
async def update_contact(contact_id: str, contact: ContactUpdate, current_user: dict = Depends(get_current_user)):
    return await ContactService.update_contact(current_user["id"], contact_id, contact)

@router.delete("/{contact_id}")
async def delete_contact(contact_id: str, current_user: dict = Depends(get_current_user)):
    return await ContactService.delete_contact(current_user["id"], contact_id)
