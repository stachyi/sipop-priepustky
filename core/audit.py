from accounts.models import User

from .models import AuditLog


def log_action(
    actor: User | None,
    action: str,
    target: str,
    *,
    acting_educator: User | None = None,
    details: dict | None = None,
) -> AuditLog:
    """Zapíše záznam do auditného logu."""
    return AuditLog.objects.create(
        actor=actor,
        acting_educator=acting_educator,
        action=action,
        target=str(target)[:255],
        details=details or {},
    )
