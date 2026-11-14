import json

from django.contrib.auth.decorators import login_required
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.utils import page_of

from .models import PushSubscription


@login_required
def notification_list(request):
    """Upozornenia po stranách; otvorením sa označia ako prečítané."""
    page = page_of(request, request.user.notifications.all())
    items = list(page)  # načítať ešte pred označením, aby nové ostali zvýraznené
    request.user.notifications.filter(read_at__isnull=True).update(read_at=timezone.now())
    return render(request, "notifications/list.html", {"items": items, "page": page})


@require_POST
@login_required
def push_subscribe(request):
    """Uloží odber Web Push z prehliadača (JSON z PushSubscription.toJSON())."""
    try:
        data = json.loads(request.body)
        endpoint = str(data["endpoint"])
        keys = data["keys"]
        p256dh, auth = str(keys["p256dh"]), str(keys["auth"])
    except (ValueError, KeyError, TypeError):
        return HttpResponseBadRequest("Neplatný odber.")
    if not endpoint.startswith("https://") or len(endpoint) > 500:
        return HttpResponseBadRequest("Neplatná adresa odberu.")
    PushSubscription.objects.update_or_create(
        endpoint=endpoint,
        defaults={"user": request.user, "p256dh": p256dh[:200], "auth": auth[:100]},
    )
    return JsonResponse({"ok": True}, status=201)
