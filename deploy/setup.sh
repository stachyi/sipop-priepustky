#!/usr/bin/env bash
# Inštalácia a aktualizácia SIPOP Priepustky na Debian 13 (spúšťa sa ako root, opakovane bezpečne).
#
#   sudo bash /srv/sipop/app/deploy/setup.sh          # inštalácia / aktualizácia po nahratí kódu
#   sudo bash /srv/sipop/app/deploy/setup.sh --demo   # navyše naplní demo dáta
#
# Kód musí byť v /srv/sipop/app (nahrá ho deploy/deploy.ps1 z Windows).
# Tajomstvá (.env, heslá) vznikajú až tu na serveri a nikdy neopúšťajú server.
set -euo pipefail

APP=/srv/sipop/app
VENV=/srv/sipop/venv
SECRETS=/srv/sipop/secrets
DEMO=false
[[ "${1:-}" == "--demo" ]] && DEMO=true

say() { printf '\n==> %s\n' "$*"; }
rand() { python3 -c "import secrets; print(secrets.token_urlsafe($1))"; }

[[ $EUID -eq 0 ]] || { echo "Spusti cez sudo."; exit 1; }
[[ -f $APP/manage.py ]] || { echo "Chýba kód v $APP"; exit 1; }

say "Balíky systému"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3 python3-venv postgresql nginx fonts-dejavu-core curl ca-certificates gnupg >/dev/null

if ! command -v cloudflared >/dev/null; then
    say "cloudflared (oficiálny repozitár Cloudflare)"
    install -d -m 0755 /usr/share/keyrings
    curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg -o /usr/share/keyrings/cloudflare-main.gpg
    echo "deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared any main" \
        > /etc/apt/sources.list.d/cloudflared.list
    apt-get update -qq
    apt-get install -y -qq cloudflared >/dev/null
fi

say "Používateľ služby"
id sipop-web >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin sipop-web
install -d -m 0700 -o root -g root "$SECRETS"

say "Databáza PostgreSQL"
if [[ ! -f $SECRETS/db-heslo ]]; then rand 24 > "$SECRETS/db-heslo"; chmod 600 "$SECRETS/db-heslo"; fi
DB_PASS=$(cat "$SECRETS/db-heslo")
if ! sudo -u postgres psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='sipop_app'" | grep -q 1; then
    sudo -u postgres psql -qc "CREATE ROLE sipop_app LOGIN PASSWORD '$DB_PASS'"
fi
if ! sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='sipop'" | grep -q 1; then
    sudo -u postgres createdb -O sipop_app -E UTF8 sipop
fi

say "Nastavenia (.env)"
if [[ ! -f $APP/.env ]]; then
    cat > "$APP/.env" <<ENV
DEBUG=False
SECRET_KEY=$(rand 50)
ALLOWED_HOSTS=localhost,127.0.0.1,.trycloudflare.com
CSRF_TRUSTED_ORIGINS=https://*.trycloudflare.com
BEHIND_PROXY=True
DATABASE_URL=postgres://sipop_app:$DB_PASS@localhost:5432/sipop
SITE_URL=https://localhost
PDF_FONT_PATH=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf
EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
DEFAULT_FROM_EMAIL=sipop@localhost
VAPID_CLAIMS_EMAIL=admin@localhost
ENV
fi
chown root:sipop-web "$APP/.env"
chmod 640 "$APP/.env"

say "Python prostredie"
[[ -d $VENV ]] || python3 -m venv "$VENV"
"$VENV/bin/pip" install -q --upgrade pip
"$VENV/bin/pip" install -q -r "$APP/requirements.txt"

manage() { (cd "$APP" && "$VENV/bin/python" manage.py "$@"); }
manage generate_vapid
manage migrate --noinput
manage createcachetable
manage collectstatic --noinput -v 0
manage check --deploy --fail-level ERROR

if $DEMO; then
    say "Demo dáta"
    manage seed_demo --force
    # superadmin nesmie mať známe demo heslo, keď je aplikácia verejne dostupná
    if [[ ! -f $SECRETS/admin-heslo ]]; then rand 18 > "$SECRETS/admin-heslo"; chmod 600 "$SECRETS/admin-heslo"; fi
    ADMIN_PASS=$(cat "$SECRETS/admin-heslo") manage shell -c \
        "import os; from accounts.models import User; u=User.objects.get(username='admin'); u.set_password(os.environ['ADMIN_PASS']); u.save()"
fi

say "Služby"
install -m 0644 "$APP/deploy/sipop.service" /etc/systemd/system/sipop.service
install -m 0644 "$APP/deploy/cloudflared-quick.service" /etc/systemd/system/cloudflared-quick.service
install -m 0755 "$APP/deploy/sipop-url" /usr/local/bin/sipop-url
install -m 0644 "$APP/deploy/nginx-sipop.conf" /etc/nginx/sites-available/sipop
ln -sf /etc/nginx/sites-available/sipop /etc/nginx/sites-enabled/sipop
rm -f /etc/nginx/sites-enabled/default
nginx -t -q
systemctl daemon-reload
systemctl enable -q --now postgresql nginx sipop cloudflared-quick
systemctl restart sipop
systemctl reload nginx

say "Kontrola"
for i in $(seq 1 20); do
    code=$(curl -s -o /dev/null -w '%{http_code}' -H 'X-Forwarded-Proto: https' http://127.0.0.1:8080/prihlasenie/ || true)
    [[ $code == 200 ]] && break
    sleep 1
done
echo "Prihlasovacia stránka cez nginx: HTTP $code"
[[ $code == 200 ]] || { journalctl -u sipop -n 30 --no-pager; exit 1; }

for i in $(seq 1 30); do URL=$(sipop-url); [[ -n $URL ]] && break; sleep 1; done
echo "Verejná adresa: ${URL:-zatiaľ nie je – skús o chvíľu: sudo sipop-url}"
