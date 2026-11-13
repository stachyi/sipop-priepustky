"""Doručenie upozornenia: záznam v aplikácii + e-mail + Web Push."""

import json
import logging

from django.conf import settings
from django.core.mail import send_mail
from pywebpush import WebPushException, webpush

from accounts.models import User

from .models import Notification

logger = logging.getLogger(__name__)

TITLE_MAX = Notification._meta.get_field("title").max_length
BODY_MAX = Notification._meta.get_field("body").max_length


def notify(user: User, title: str, body: str = "", url: str = "") -> Notification:
    """Pošle upozornenie jednému používateľovi. Chyba e-mailu ani pushu nič nezablokuje."""
    # skrátime na dĺžku stĺpcov – dlhý názov akcie nesmie zhodiť odoslanie upozornenia
    title, body = title[:TITLE_MAX], body[:BODY_MAX]
    notification = Notification.objects.create(user=user, title=title, body=body, url=url)
    if user.email:
        link = f"\n\n{settings.SITE_URL}{url}" if url else ""
        send_mail(
            f"SIPOP: {' '.join(title.split())}",  # bez nových riadkov v hlavičke
            f"{body}{link}",
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
            fail_silently=True,
        )
    send_push(user, title, body, url)
    return notification


def send_push(user: User, title: str, body: str = "", url: str = "") -> int:
    """Pošle Web Push na všetky prehliadače používateľa. Vráti počet úspešných."""
    if not (settings.VAPID_PRIVATE_KEY and settings.VAPID_PUBLIC_KEY):
        return 0  # push nie je nakonfigurovaný (chýbajú kľúče v .env)
    payload = json.dumps({"title": title, "body": body, "url": url})
    sent = 0
    for sub in user.push_subscriptions.all():
        try:
            webpush(
                subscription_info={
                    "endpoint": sub.endpoint,
                    "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
                },
                data=payload,
                vapid_private_key=settings.VAPID_PRIVATE_KEY,
                vapid_claims={"sub": f"mailto:{settings.VAPID_CLAIMS_EMAIL}"},
                timeout=5,
            )
            sent += 1
        except WebPushException as exc:
            status = getattr(exc.response, "status_code", None)
            if status in (404, 410):
                sub.delete()  # prehliadač odber zrušil
            else:
                logger.warning("Web Push zlyhal pre %s: %s", user, exc)
    return sent
