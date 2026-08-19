import json
from typing import Dict, Any, Tuple
from app.config import settings

def normalize_whatsapp_number(phone: str) -> str:
    """
    Normalizes a phone number to WhatsApp format.
    Handles Indian numbers correctly without double-prefixing.
    """
    value = str(phone or "").strip()
    if not value:
        raise ValueError("Empty phone number")
        
    if value.startswith("whatsapp:"):
        return value
        
    # If it has a +, we assume it's already an international number
    if value.startswith("+"):
        return f"whatsapp:{value}"
        
    # If it starts with 91, assume it's an Indian number without a plus
    if value.startswith("91") and len(value) == 12:
        return f"whatsapp:+{value}"
        
    # Otherwise, default to prepending +91 for Indian numbers
    return f"whatsapp:+91{value}"

def send_whatsapp_message(to_number: str, body: str) -> Tuple[bool, str, Any]:
    """
    Sends a WhatsApp message via Twilio.
    Returns:
        Tuple of (success: bool, message: str, sid_or_error_code: Any)
    """
    if not (settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN and settings.TWILIO_FROM_NUMBER):
        return False, "Twilio configuration is missing", None

    try:
        from twilio.rest import Client
        from twilio.base.exceptions import TwilioRestException
        
        client = Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
        
        normalized_number = normalize_whatsapp_number(to_number)
        
        try:
            # If Content API SID is configured, we can use it to avoid 21654 issues with templates
            # But normally for sandbox, we use body if inside 24h window.
            kwargs = {
                "from_": settings.TWILIO_FROM_NUMBER,
                "to": normalized_number,
            }
            
            if settings.TWILIO_CONTENT_SID:
                kwargs["content_sid"] = settings.TWILIO_CONTENT_SID
                # SafeGuard generic template variable if needed, or pass empty.
                kwargs["content_variables"] = json.dumps({"1": body})
            else:
                kwargs["body"] = body
                
            message = client.messages.create(**kwargs)
            return True, "Success", message.sid
            
        except TwilioRestException as exc:
            error_code = getattr(exc, "code", None)
            
            # Common Sandbox Errors
            # 21654: ContentSid Required
            # 21655: ContentVariables missing or invalid
            # 63016 or 63003: Failed to send free-form message because 24h window is closed
            if error_code in (21654, 21655, 63016, 63003, 21612):
                err_msg = (
                    f"Recipient has not joined the Twilio Sandbox or the 24-hour session expired. "
                    f"They must send 'join <sandbox-word>' to {settings.TWILIO_FROM_NUMBER.replace('whatsapp:', '')} first."
                )
                return False, err_msg, error_code
                
            return False, f"Twilio API Error: {str(exc)}", error_code
            
    except Exception as exc:
        return False, f"Internal Error: {str(exc)}", None
