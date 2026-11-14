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
    """Chyba e-mailu ani pushu nic nezablokuje."""
    # dlhy nazov akcie nesmie zhodit odoslanie
    title, body = title[:TITLE_MAX], body[:BODY_MAX]
    notification = Notification.objects.create(user=user, title=title, body=body, url=url)
    if user.email:
        link = f"\n\n{settings.SITE_URL}{url}" if url else ""
        send_mail(
            f"SIPOP: {' '.join(title.split())}",  # bez novych riadkov v hlavicke
            f"{body}{link}",
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
            fail_silently=True,
        )
    send_push(user, title, body, url)
    return notification


def send_push(user: User, title: str, body: str = "", url: str = "") -> int:
    """Vrati pocet uspesnych."""
    if not (settings.VAPID_PRIVATE_KEY and settings.VAPID_PUBLIC_KEY):
        return 0  # chybaju VAPID kluce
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
                sub.delete()  # prehliadac odber zrusil
            else:
                logger.warning("Web Push zlyhal pre %s: %s", user, exc)
    return sent
