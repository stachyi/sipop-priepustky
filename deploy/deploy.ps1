# Nahrá aktuálny commit (HEAD) do VM a spustí na nej setup.sh.
#
#   powershell -ExecutionPolicy Bypass -File deploy\deploy.ps1          # aktualizácia
#   powershell -ExecutionPolicy Bypass -File deploy\deploy.ps1 -Demo    # + demo dáta
#
# Nahráva sa len to, čo je commitnuté (git archive) – .env ani lokálne súbory sa na server nedostanú.
param(
    [switch]$Demo,
    [string]$VmName = "sipop-server",
    [string]$Key = "$env:USERPROFILE\.ssh\sipop_vm",
    [string]$PasswordFile = "$env:USERPROFILE\.ssh\sipop_vm_heslo.txt"
)
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$vbox = "C:\Program Files\Oracle\VirtualBox\VBoxManage.exe"

# IP adresa VM (hlási ju VirtualBox Guest Additions)
# (`guestproperty get` vo VirtualBoxe 7.2 vracia „No value set!“, enumerate funguje)
$line = & $vbox guestproperty enumerate $VmName | Select-String "Net/0/V4/IP\s*=" | Select-Object -First 1
$ip = if ($line -match "'([\d.]+)'") { $Matches[1] } else { "" }
if ($ip -notmatch "^\d+\.\d+\.\d+\.\d+$") { throw "VM '$VmName' nebeží alebo ešte nemá IP adresu." }
Write-Host "VM: $ip"

$archive = Join-Path $env:TEMP "sipop-app.tar.gz"
git -C $repo archive --format=tar.gz -o $archive HEAD
$ssh = @("-i", $Key, "-o", "StrictHostKeyChecking=accept-new", "-o", "BatchMode=yes")
scp @ssh $archive "sipop@${ip}:/tmp/sipop-app.tar.gz"
Remove-Item $archive

# .env a staticfiles na serveri ostávajú, kód sa nahradí
$flag = if ($Demo) { "--demo" } else { "" }
# PowerShell 5.1 posiela do rúry BOM na začiatku a CRLF na konci – inak by boli súčasťou hesla pre sudo
$remote = "sed -e '1s/^\xEF\xBB\xBF//' -e 's/\r$//' | sudo -S -p '' bash -c 'mkdir -p /srv/sipop/app && find /srv/sipop/app -mindepth 1 -maxdepth 1 ! -name .env ! -name staticfiles -exec rm -rf {} + && tar -xzf /tmp/sipop-app.tar.gz -C /srv/sipop/app && rm /tmp/sipop-app.tar.gz && bash /srv/sipop/app/deploy/setup.sh $flag'"
# Varovania zo servera idú na stderr – PowerShell by ich pri "Stop" bral ako chybu a skript
# prerušil uprostred setup.sh. O úspechu rozhoduje návratový kód ssh.
$ErrorActionPreference = "Continue"
(Get-Content $PasswordFile -Raw).Trim() | ssh @ssh "sipop@$ip" $remote 2>&1 | ForEach-Object {
    if ($_ -is [System.Management.Automation.ErrorRecord]) { $_.Exception.Message } else { $_ }
}
if ($LASTEXITCODE -ne 0) { throw "Nasadenie zlyhalo (kód $LASTEXITCODE)." }
