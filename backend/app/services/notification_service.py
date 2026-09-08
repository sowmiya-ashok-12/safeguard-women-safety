import os
import re
import urllib.parse
from abc import ABC, abstractmethod
from enum import Enum
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timezone
from pydantic import BaseModel
from app.config import settings

class NotificationState(str, Enum):
    PREPARED = "prepared"
    QUEUED = "queued"
    SENDING = "sending"
    SENT = "sent"
    DELIVERED = "delivered"
    FAILED = "failed"
    SKIPPED = "skipped"
    CONFIG_REQUIRED = "config_required"

class NotificationResult(BaseModel):
    contact_name: str
    recipient: str
    provider: str
    notification_type: str  # "emergency" | "resolution" | "video_evidence" | "test"
    status: NotificationState
    auto_delivered: bool
    deep_link: Optional[str] = None
    message_id: Optional[str] = None
    error_message: Optional[str] = None
    attempted_at: datetime = datetime.now(timezone.utc)

def normalize_phone_number(phone: str) -> str:
    """
    Sanitizes and normalizes a phone number for SMS/WhatsApp.
    Removes whitespace, hyphens, and brackets.
    Handles international formatting safely without duplicates.
    """
    clean = re.sub(r"[^\d+]", "", str(phone or "").strip())
    if not clean:
        raise ValueError("Empty phone number")
    
    # If already starts with +, keep it
    if clean.startswith("+"):
        return clean
        
    # If starts with 91 and is 12 digits, prepend +
    if clean.startswith("91") and len(clean) == 12:
        return f"+{clean}"
        
    # If 10 digits (standard Indian mobile number), prepend +91
    if len(clean) == 10:
        return f"+91{clean}"
        
    # Otherwise return with +
    return f"+{clean}"

class BaseNotificationProvider(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        pass

    @abstractmethod
    def is_configured(self) -> bool:
        pass

    @property
    @abstractmethod
    def is_automatic(self) -> bool:
        pass

    @abstractmethod
    async def send_notification(
        self,
        recipient: str,
        message: str,
        notification_type: str,
        contact_name: str = "Contact",
        context: Optional[Dict[str, Any]] = None
    ) -> NotificationResult:
        pass

class TwilioWhatsAppProvider(BaseNotificationProvider):
    @property
    def name(self) -> str:
        return "TwilioWhatsApp"

    def is_configured(self) -> bool:
        return bool(
            settings.TWILIO_ACCOUNT_SID
            and settings.TWILIO_AUTH_TOKEN
            and settings.TWILIO_FROM_NUMBER
        )

    @property
    def is_automatic(self) -> bool:
        return True

    async def send_notification(
        self,
        recipient: str,
        message: str,
        notification_type: str,
        contact_name: str = "Contact",
        context: Optional[Dict[str, Any]] = None
    ) -> NotificationResult:
        now = datetime.now(timezone.utc)
        if not self.is_configured():
            return NotificationResult(
                contact_name=contact_name,
                recipient=recipient,
                provider=self.name,
                notification_type=notification_type,
                status=NotificationState.CONFIG_REQUIRED,
                auto_delivered=False,
                error_message="Twilio configuration is missing",
                attempted_at=now
            )

        try:
            from app.services.twilio_service import send_whatsapp_message, normalize_whatsapp_number
            whatsapp_number = normalize_whatsapp_number(recipient)
            success, msg, info = send_whatsapp_message(
                to_number=whatsapp_number,
                body=message
            )
            if success:
                return NotificationResult(
                    contact_name=contact_name,
                    recipient=recipient,
                    provider=self.name,
                    notification_type=notification_type,
                    status=NotificationState.SENT,
                    auto_delivered=True,
                    message_id=str(info),
                    attempted_at=now
                )
            else:
                return NotificationResult(
                    contact_name=contact_name,
                    recipient=recipient,
                    provider=self.name,
                    notification_type=notification_type,
                    status=NotificationState.FAILED,
                    auto_delivered=False,
                    error_message=str(msg),
                    attempted_at=now
                )
        except Exception as exc:
            return NotificationResult(
                contact_name=contact_name,
                recipient=recipient,
                provider=self.name,
                notification_type=notification_type,
                status=NotificationState.FAILED,
                auto_delivered=False,
                error_message=str(exc),
                attempted_at=now
            )

class DemoWhatsAppDeepLinkProvider(BaseNotificationProvider):
    @property
    def name(self) -> str:
        return "DemoWhatsAppDeepLink"

    def is_configured(self) -> bool:
        return True

    @property
    def is_automatic(self) -> bool:
        return False

    async def send_notification(
        self,
        recipient: str,
        message: str,
        notification_type: str,
        contact_name: str = "Contact",
        context: Optional[Dict[str, Any]] = None
    ) -> NotificationResult:
        now = datetime.now(timezone.utc)
        try:
            clean_digits = re.sub(r"\D", "", recipient)
            encoded_text = urllib.parse.quote(message)
            deep_link = f"https://wa.me/{clean_digits}?text={encoded_text}"
            
            return NotificationResult(
                contact_name=contact_name,
                recipient=recipient,
                provider=self.name,
                notification_type=notification_type,
                status=NotificationState.PREPARED,
                auto_delivered=False,
                deep_link=deep_link,
                attempted_at=now
            )
        except Exception as exc:
            return NotificationResult(
                contact_name=contact_name,
                recipient=recipient,
                provider=self.name,
                notification_type=notification_type,
                status=NotificationState.FAILED,
                auto_delivered=False,
                error_message=str(exc),
                attempted_at=now
            )

class NotificationService:
    def __init__(self):
        self.providers: List[BaseNotificationProvider] = [
            TwilioWhatsAppProvider(),
            DemoWhatsAppDeepLinkProvider(),
        ]

    def validate_contact(self, contact: Dict[str, Any]) -> Tuple[bool, str, Optional[str]]:
        phone = contact.get("phone")
        if not phone or not str(phone).strip():
            return False, "", "Contact phone number is missing"
        try:
            normalized = normalize_phone_number(str(phone))
            digits = re.sub(r"\D", "", normalized)
            if len(digits) < 8:
                return False, str(phone), "Phone number is too short"
            return True, normalized, None
        except Exception as e:
            return False, str(phone), f"Invalid phone format: {str(e)}"

    async def log_notification_attempt(self, database, result: NotificationResult, event_id: str):
        if database is None:
            return
        try:
            doc = {
                "event_id": event_id,
                "contact_name": result.contact_name,
                "recipient": result.recipient,
                "provider": result.provider,
                "notification_type": result.notification_type,
                "status": result.status.value,
                "auto_delivered": result.auto_delivered,
                "message_id": result.message_id,
                "error_message": result.error_message,
                "deep_link": result.deep_link,
                "attempted_at": result.attempted_at,
            }
            await database.notification_logs.insert_one(doc)
        except Exception as ex:
            print(f"Failed to log notification attempt: {ex}")

    async def dispatch_emergency_notification(
        self,
        user_name: str,
        tracking_url: str,
        contacts: List[Dict[str, Any]],
        event_id: str,
        database=None
    ) -> Dict[str, Any]:
        message_body = (
            f"🚨 SAFE GUARD EMERGENCY SOS\n\n"
            f"{user_name} has activated an emergency SOS and may need immediate help.\n\n"
            f"📍 Track live location:\n"
            f"{tracking_url}\n\n"
            f"🔴 Status: ACTIVE\n"
            f"Please check immediately and contact if necessary."
        )

        results: List[NotificationResult] = []
        seen_recipients = set()

        for contact in contacts:
            c_name = contact.get("name", "Emergency Contact")
            is_valid, normalized_phone, error_msg = self.validate_contact(contact)
            
            if not is_valid:
                res = NotificationResult(
                    contact_name=c_name,
                    recipient=contact.get("phone", "unknown"),
                    provider="Validation",
                    notification_type="emergency",
                    status=NotificationState.FAILED,
                    auto_delivered=False,
                    error_message=error_msg,
                    attempted_at=datetime.now(timezone.utc)
                )
                results.append(res)
                await self.log_notification_attempt(database, res, event_id)
                continue

            if normalized_phone in seen_recipients:
                continue
            seen_recipients.add(normalized_phone)

            attempt = await DemoWhatsAppDeepLinkProvider().send_notification(
                recipient=normalized_phone,
                message=message_body,
                notification_type="emergency",
                contact_name=c_name,
                context={"event_id": event_id, "tracking_url": tracking_url}
            )
            results.append(attempt)
            await self.log_notification_attempt(database, attempt, event_id)

        sent_count = sum(1 for r in results if r.status == NotificationState.SENT)
        prepared_count = sum(1 for r in results if r.status == NotificationState.PREPARED)
        failed_count = sum(1 for r in results if r.status == NotificationState.FAILED)
        auto_delivered = False

        return {
            "total_contacts": len(contacts),
            "sent_count": sent_count,
            "prepared_count": prepared_count,
            "failed_count": failed_count,
            "auto_delivered": auto_delivered,
            "results": [r.model_dump() for r in results]
        }

    async def dispatch_resolution_notification(
        self,
        user_name: str,
        contacts: List[Dict[str, Any]],
        event_id: str,
        database=None
    ) -> Dict[str, Any]:
        message_body = (
            f"✅ SAFE GUARD SOS RESOLVED\n\n"
            f"{user_name} has marked the emergency SOS as resolved and is safe.\n\n"
            f"📍 Live location tracking has ended.\n"
            f"Please note that the emergency session is no longer actively sharing location."
        )

        results: List[NotificationResult] = []
        seen_recipients = set()

        for contact in contacts:
            c_name = contact.get("name", "Emergency Contact")
            is_valid, normalized_phone, error_msg = self.validate_contact(contact)
            
            if not is_valid:
                res = NotificationResult(
                    contact_name=c_name,
                    recipient=contact.get("phone", "unknown"),
                    provider="Validation",
                    notification_type="resolution",
                    status=NotificationState.FAILED,
                    auto_delivered=False,
                    error_message=error_msg,
                    attempted_at=datetime.now(timezone.utc)
                )
                results.append(res)
                await self.log_notification_attempt(database, res, event_id)
                continue

            if normalized_phone in seen_recipients:
                continue
            seen_recipients.add(normalized_phone)

            delivered = False
            for provider in self.providers:
                if provider.is_automatic and provider.is_configured():
                    attempt = await provider.send_notification(
                        recipient=normalized_phone,
                        message=message_body,
                        notification_type="resolution",
                        contact_name=c_name,
                        context={"event_id": event_id}
                    )
                    results.append(attempt)
                    await self.log_notification_attempt(database, attempt, event_id)
                    if attempt.status == NotificationState.SENT:
                        delivered = True
                        break

            if not delivered:
                fallback_provider = DemoWhatsAppDeepLinkProvider()
                attempt = await fallback_provider.send_notification(
                    recipient=normalized_phone,
                    message=message_body,
                    notification_type="resolution",
                    contact_name=c_name,
                    context={"event_id": event_id}
                )
                results.append(attempt)
                await self.log_notification_attempt(database, attempt, event_id)

        sent_count = sum(1 for r in results if r.status == NotificationState.SENT)
        prepared_count = sum(1 for r in results if r.status == NotificationState.PREPARED)
        failed_count = sum(1 for r in results if r.status == NotificationState.FAILED)
        auto_delivered = sent_count > 0 and prepared_count == 0

        return {
            "total_contacts": len(contacts),
            "sent_count": sent_count,
            "prepared_count": prepared_count,
            "failed_count": failed_count,
            "auto_delivered": auto_delivered,
            "results": [r.model_dump() for r in results]
        }

    async def dispatch_video_notification(
        self,
        user_name: str,
        secure_video_url: str,
        contacts: List[Dict[str, Any]],
        event_id: str,
        maps_url: Optional[str] = None,
        database=None
    ) -> Dict[str, Any]:
        maps_part = f"📍 Location:\n{maps_url}\n\n" if maps_url else ""
        message_body = (
            f"🚨 SafeGuard Emergency Video\n\n"
            f"An SOS emergency video has been recorded.\n\n"
            f"{maps_part}"
            f"🎥 Emergency video:\n"
            f"{secure_video_url}\n\n"
            f"This link expires after 24 hours."
        )

        results: List[NotificationResult] = []
        seen_recipients = set()

        for contact in contacts:
            c_name = contact.get("name", "Emergency Contact")
            is_valid, normalized_phone, error_msg = self.validate_contact(contact)
            if not is_valid:
                continue

            if normalized_phone in seen_recipients:
                continue
            seen_recipients.add(normalized_phone)

            attempt = await DemoWhatsAppDeepLinkProvider().send_notification(
                recipient=normalized_phone,
                message=message_body,
                notification_type="video_evidence",
                contact_name=c_name,
                context={"event_id": event_id}
            )
            results.append(attempt)
            await self.log_notification_attempt(database, attempt, event_id)

        sent_count = sum(1 for r in results if r.status == NotificationState.SENT)
        prepared_count = sum(1 for r in results if r.status == NotificationState.PREPARED)

        return {
            "total_contacts": len(contacts),
            "sent_count": sent_count,
            "prepared_count": prepared_count,
            "auto_delivered": False,
            "results": [r.model_dump() for r in results]
        }

    async def dispatch_combined_emergency_notification(
        self,
        user_name: str,
        tracking_url: str,
        secure_video_url: str,
        contacts: List[Dict[str, Any]],
        event_id: str,
        database=None
    ) -> Dict[str, Any]:
        message_body = (
            "🚨 SAFEGUARD EMERGENCY ALERT\n\n"
            f"{user_name} has activated an emergency SOS.\n\n"
            "📍 LIVE LOCATION / TRACKING:\n"
            f"{tracking_url}\n\n"
            "🎥 EMERGENCY VIDEO:\n"
            f"{secure_video_url}\n\n"
            "⚠️ Please check immediately and contact emergency services if necessary."
        )

        results: List[NotificationResult] = []
        seen_recipients = set()
        for contact in contacts:
            contact_name = contact.get("name", "Emergency Contact")
            is_valid, normalized_phone, error_message = self.validate_contact(contact)
            if not is_valid:
                result = NotificationResult(
                    contact_name=contact_name,
                    recipient=contact.get("phone", "unknown"),
                    provider="Validation",
                    notification_type="combined_emergency",
                    status=NotificationState.FAILED,
                    auto_delivered=False,
                    error_message=error_message,
                    attempted_at=datetime.now(timezone.utc),
                )
                results.append(result)
                await self.log_notification_attempt(database, result, event_id)
                continue

            if normalized_phone in seen_recipients:
                continue
            seen_recipients.add(normalized_phone)

            result = await DemoWhatsAppDeepLinkProvider().send_notification(
                recipient=normalized_phone,
                message=message_body,
                notification_type="combined_emergency",
                contact_name=contact_name,
                context={
                    "event_id": event_id,
                    "tracking_url": tracking_url,
                    "secure_video_url": secure_video_url,
                },
            )
            results.append(result)
            await self.log_notification_attempt(database, result, event_id)

        prepared_count = sum(1 for result in results if result.status == NotificationState.PREPARED)
        failed_count = sum(1 for result in results if result.status == NotificationState.FAILED)
        return {
            "total_contacts": len(contacts),
            "sent_count": 0,
            "prepared_count": prepared_count,
            "failed_count": failed_count,
            "auto_delivered": False,
            "results": [result.model_dump() for result in results],
        }

notification_service = NotificationService()
