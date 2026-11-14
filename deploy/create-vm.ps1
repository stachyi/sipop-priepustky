# Vytvorí VM „sipop-server“ a automaticky do nej nainštaluje Debian (bez grafického prostredia).
#
#   powershell -ExecutionPolicy Bypass -File deploy\create-vm.ps1 -Iso C:\cesta\debian-13.x-amd64-netinst.iso
#
# Potrebuje: SSH kľúč %USERPROFILE%\.ssh\sipop_vm(.pub) a heslo v %USERPROFILE%\.ssh\sipop_vm_heslo.txt.
# Inštalácia beží bez okna 15–30 min; VM sa potom sama reštartuje a ohlási IP adresu.
param(
    [Parameter(Mandatory)] [string]$Iso,
    [string]$Name = "sipop-server",
    [string]$Bridge = "Realtek USB GbE Family Controller",
    [int]$MemoryMb = 2048,
    [int]$DiskMb = 20480
)
$ErrorActionPreference = "Stop"
# Na tomto PC je zapnutá izolácia jadra (VBS), VirtualBox preto beží cez Hyper-V (NEM).
# V tomto režime sa inštalátor s 2 CPU zasekával pri delení disku – 1 CPU funguje spoľahlivo.
$vb = "C:\Program Files\Oracle\VirtualBox\VBoxManage.exe"
$templates = "C:\Program Files\Oracle\VirtualBox\UnattendedTemplates"
$dir = Join-Path "$env:USERPROFILE\VirtualBox VMs" $Name
$pw = (Get-Content "$env:USERPROFILE\.ssh\sipop_vm_heslo.txt" -Raw).Trim()
$key = (Get-Content "$env:USERPROFILE\.ssh\sipop_vm.pub" -Raw).Trim()

# Šablóna VirtualBoxu + balík sudo (minimálna inštalácia ho nemá)
$template = Join-Path $env:TEMP "sipop_debian_preseed.cfg"
(Get-Content "$templates\debian_preseed.cfg" -Raw) -replace "pkgsel/include string openssh-server", "pkgsel/include string openssh-server sudo" |
    Set-Content -Encoding ascii $template

& $vb createvm --name $Name --ostype Debian_64 --register | Out-Null
& $vb modifyvm $Name --memory $MemoryMb --cpus 1 --paravirt-provider none --nic1 bridged --bridgeadapter1 $Bridge `
    --graphicscontroller vmsvga --vram 16 --audio-enabled off --usb-ohci off --rtc-use-utc on
& $vb createmedium disk --filename "$dir\$Name.vdi" --size $DiskMb --format VDI | Out-Null
& $vb storagectl $Name --name SATA --add sata --controller IntelAhci --portcount 2
& $vb storageattach $Name --storagectl SATA --port 0 --device 0 --type hdd --medium "$dir\$Name.vdi"
& $vb storagectl $Name --name IDE --add ide

# Príkaz po inštalácii beží v prostredí inštalátora – do nového systému sa dostane cez chroot /target.
# Skript je v base64, aby ho nepoškodili úvodzovky pri odovzdávaní z PowerShellu.
$script = @"
mkdir -p /home/sipop/.ssh
echo '$key' > /home/sipop/.ssh/authorized_keys
chmod 700 /home/sipop/.ssh
chmod 600 /home/sipop/.ssh/authorized_keys
chown -R sipop:sipop /home/sipop/.ssh
usermod -aG sudo sipop
"@ -replace "`r", ""
$b64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($script))
$post = "chroot /target /bin/sh -c 'echo $b64 | base64 -d | sh'"

& $vb unattended install $Name --iso=$Iso --script-template=$template `
    --user=sipop --user-password=$pw --admin-password=$pw --full-user-name="SIPOP Server" `
    --hostname="sipop-server.local" --locale=en_US --country=SK --time-zone=Europe/Bratislava `
    --package-selection-adjustment=minimal --install-additions `
    --post-install-command=$post --start-vm=headless | Select-String "Starting|started"
