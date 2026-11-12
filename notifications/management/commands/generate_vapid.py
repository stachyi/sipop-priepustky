"""Vygeneruje VAPID kľúče pre Web Push a zapíše ich do .env (súkromný kľúč sa nevypisuje)."""

import base64
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.conf import settings
from django.core.management.base import BaseCommand


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class Command(BaseCommand):
    help = "Vygeneruje VAPID kľúče a zapíše ich do .env, ak tam ešte nie sú."

    def add_arguments(self, parser):
        parser.add_argument("--env-file", default=str(Path(settings.BASE_DIR) / ".env"))

    def handle(self, *args, **options):
        path = Path(options["env_file"])
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        current = dict(line.split("=", 1) for line in lines if "=" in line)
        if current.get("VAPID_PRIVATE_KEY") and current.get("VAPID_PUBLIC_KEY"):
            self.stdout.write("VAPID kľúče už v .env sú – nič nemením.")
            return

        key = ec.generate_private_key(ec.SECP256R1())
        private = _b64url(key.private_numbers().private_value.to_bytes(32, "big"))
        public = _b64url(
            key.public_key().public_bytes(
                serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
            )
        )

        new_values = {"VAPID_PUBLIC_KEY": public, "VAPID_PRIVATE_KEY": private}
        out = []
        for line in lines:
            name = line.split("=", 1)[0]
            out.append(f"{name}={new_values.pop(name)}" if name in new_values else line)
        out += [f"{name}={value}" for name, value in new_values.items()]
        path.write_text("\n".join(out) + "\n", encoding="utf-8")
        self.stdout.write(
            self.style.SUCCESS(f"VAPID kľúče zapísané do {path.name}. Reštartuj server.")
        )
