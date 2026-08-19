from fastapi import APIRouter, Depends, HTTPException
from app.database import get_database
from app.dependencies import get_current_user
from app.config import settings
from app.services.twilio_service import send_whatsapp_message, normalize_whatsapp_number

router = APIRouter(prefix="/whatsapp", tags=["WhatsApp"])


@router.post("/test")
async def test_whatsapp(current_user=Depends(get_current_user)):
    if not (
        settings.TWILIO_ACCOUNT_SID
        and settings.TWILIO_AUTH_TOKEN
        and settings.TWILIO_FROM_NUMBER
    ):
        raise HTTPException(
            status_code=503,
            detail="Twilio WhatsApp configuration is missing on the backend.",
        )

    database = get_database()
    contacts = await database.emergency_contacts.find(
        {"user_id": str(current_user["id"])}
    ).to_list(length=20)

    if not contacts:
        raise HTTPException(
            status_code=400,
            detail="Add at least one emergency contact before testing WhatsApp.",
        )

    results = []
    for contact in contacts:
        phone = contact.get("phone")
        if not phone:
            continue

        try:
            to_number = normalize_whatsapp_number(phone)
            success, msg, info = send_whatsapp_message(
                to_number=to_number,
                body="✅ SafeGuard WhatsApp connection test succeeded. Emergency alerts are connected."
            )
            
            if success:
                results.append({
                    "name": contact.get("name", "Contact"),
                    "phone": to_number,
                    "success": True,
                    "sid": info,
                    "status": "queued",
                })
            else:
                results.append({
                    "name": contact.get("name", "Contact"),
                    "phone": to_number,
                    "success": False,
                    "error": msg,
                    "code": info,
                })
        except Exception as exc:
            results.append({
                "name": contact.get("name", "Contact"),
                "phone": str(phone),
                "success": False,
                "error": str(exc),
            })

    if not results:
        raise HTTPException(
            status_code=400,
            detail="Emergency contacts do not contain usable phone numbers.",
        )

    success_count = sum(1 for item in results if item["success"])
    return {
        "success": success_count > 0,
        "sent_count": success_count,
        "total_count": len(results),
        "results": results,
    }
