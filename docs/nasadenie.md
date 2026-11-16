# Nasadenie na server (VirtualBox + Debian 13)

Aplikácia beží na samostatnom virtuálnom serveri tak, ako by bežala v praxi – nie cez vývojový
`runserver`.

```
Mobil / prehliadač ──HTTPS──► Cloudflare ──tunel──► VM „sipop-server“ (Debian 13)
                                                     ├─ cloudflared   – odchádzajúci tunel, žiadny otvorený port
                                                     ├─ nginx :8080   – statické súbory, proxy (len lokálne)
                                                     ├─ gunicorn :8001 – Django aplikácia (3 procesy)
                                                     └─ PostgreSQL    – databáza
```

**Prečo takto**
- **gunicorn** namiesto `runserver`: `runserver` je len na vývoj (jeden proces, nie je bezpečný).
- **nginx** posiela statické súbory priamo z disku a pred aplikáciu dáva štandardnú proxy.
- **Cloudflare Tunnel** dá aplikácii verejnú HTTPS adresu bez verejnej IP a bez otvárania portov
  na routeri. HTTPS je nutné: bez neho nefunguje inštalácia PWA, service worker ani Web Push.
- nginx počúva len na `127.0.0.1`, takže jediná cesta dnu je tunel. Preto môže Django veriť
  hlavičke `X-Forwarded-Proto` (`BEHIND_PROXY=True`) a vie, že spojenie bolo HTTPS.
- Tajomstvá (`SECRET_KEY`, heslo databázy, VAPID kľúče, heslo admina) vznikajú až na serveri
  v `setup.sh` a nikdy nejdú do gitu ani späť na počítač.

## Súbory

| Súbor | Účel |
|---|---|
| `deploy/create-vm.ps1` | vytvorí VM a automaticky nainštaluje Debian (minimálny, bez grafiky) |
| `deploy/setup.sh` | inštalácia aj aktualizácia na serveri (balíky, DB, `.env`, venv, migrácie, služby) – dá sa spúšťať opakovane |
| `deploy/deploy.ps1` | z Windows: zabalí commit, nahrá ho do VM cez SSH a spustí `setup.sh` |
| `deploy/sipop.service` | systemd služba pre gunicorn (beží ako používateľ `sipop-web` bez práv meniť systém) |
| `deploy/nginx-sipop.conf` | nginx: `/static/` z disku, ostatné do gunicornu |
| `deploy/cloudflared-quick.service` | rýchly tunel bez účtu (adresa `*.trycloudflare.com`) |
| `deploy/sipop-url` | vypíše aktuálnu verejnú adresu tunela |

## VM

- Názov `sipop-server`, Debian 13.7, 2 GB RAM, 1 CPU, disk 20 GB.
- **Prečo 1 CPU:** vo Windows je zapnutá izolácia jadra (Virtualization-Based Security). Tá drží
  hardvérovú virtualizáciu (VT-x), takže VirtualBox beží cez Hyper-V (režim NEM – v `VBox.log`:
  „VT-x is not available, fall back to NEM“). V tomto režime sa VM s 2 CPU zasekávala; s 1 CPU
  beží stabilne. Pre malú školskú aplikáciu 1 CPU stačí.
- Sieť **NAT** s presmerovaním portov: SSH na `127.0.0.1:2222`, web na `127.0.0.1:8080`.
  Pôvodne bola bridged cez USB ethernet, ale bez zapojeného adaptéra sa VM nedala spustiť.
  Tunel Cloudflare potrebuje len odchádzajúce spojenie, takže NAT funguje na akejkoľvek sieti.
- Používateľ `sipop` (sudo). Prihlasovanie cez SSH kľúč `%USERPROFILE%\.ssh\sipop_vm`,
  heslo používateľa je v `%USERPROFILE%\.ssh\sipop_vm_heslo.txt` (len na tomto počítači).
- Vytvorená automaticky skriptom `deploy/create-vm.ps1` (`VBoxManage unattended install`, Guest Additions).
  Prvý pokus nainštaloval celé GNOME (VirtualBox bez `--package-selection-adjustment=minimal` necháva
  predvolený výber Debianu) a vlastný príkaz po inštalácii bežal mimo nového systému – preto `chroot /target`.

## Bežná práca

Spustenie a vypnutie VM (bez okna):
```powershell
& "C:\Program Files\Oracle\VirtualBox\VBoxManage.exe" startvm sipop-server --type headless
& "C:\Program Files\Oracle\VirtualBox\VBoxManage.exe" controlvm sipop-server acpipowerbutton
```

Nahratie novej verzie (najprv commitni zmeny):
```powershell
cd "C:\Users\loser\OneDrive\Počítač\Maturita\maturitna_praca"
powershell -ExecutionPolicy Bypass -File deploy\deploy.ps1
```

Verejná adresa (mení sa pri každom reštarte tunela / VM):
```powershell
ssh -i $env:USERPROFILE\.ssh\sipop_vm -p 2222 sipop@127.0.0.1 sudo sipop-url
```

Logy na serveri:
```bash
journalctl -u sipop -f              # Django / gunicorn (aj chyby 500)
journalctl -u cloudflared-quick -f  # tunel
sudo tail -f /var/log/nginx/error.log
```

Heslo superadmina (`/admin/`, používateľ `admin`) je náhodné: `sudo cat /srv/sipop/secrets/admin-heslo`.
Ostatné demo účty majú heslo `demo1234` – **na verejnej adrese ide len o ukážkové dáta**.

## Pevná adresa na vlastnej doméne (voliteľné)

Rýchly tunel je na ukážku; adresa sa mení. Na stálu adresu treba doménu pridanú do Cloudflare
(bezplatný účet). Potom na serveri:

```bash
cloudflared tunnel login                                  # otvorí odkaz na prihlásenie do Cloudflare
cloudflared tunnel create sipop
cloudflared tunnel route dns sipop priepustky.tvojadomena.sk
sudo mkdir -p /etc/cloudflared
sudo tee /etc/cloudflared/config.yml >/dev/null <<EOF
tunnel: sipop
credentials-file: /home/sipop/.cloudflared/<ID-TUNELA>.json
ingress:
  - hostname: priepustky.tvojadomena.sk
    service: http://127.0.0.1:8080
  - service: http_status:404
EOF
sudo cloudflared service install
sudo systemctl disable --now cloudflared-quick
```

A v `/srv/sipop/app/.env` doplniť doménu do `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`
(`https://priepustky.tvojadomena.sk`) a `SITE_URL`, potom `sudo systemctl restart sipop`.
