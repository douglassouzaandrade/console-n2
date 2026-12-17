# Laboratorio virtual - Fase 1, versao 2 (rodar no PowerShell do WINDOWS, nao no Debian)
#   powershell -ExecutionPolicy Bypass -File "<pasta do projeto>\lab-fase1.ps1"
# Deixe o computador na tomada. O Lubuntu pode ficar desligado.
# 1. Confere o Python  2. Desliga o Debian, acrescenta a placa host-only (com nova tentativa) e religa
# 3. Configura 192.168.56.10 no Debian (pede a senha do SSH e a do sudo)
$vbox = "C:\Program Files\Oracle\VirtualBox\VBoxManage.exe"
$log  = Join-Path $PSScriptRoot "lab-fase1.txt"
function Msg($t) { Write-Host "== $t ==" -ForegroundColor Cyan; Add-Content $log "== $t" }
function Estado($vm) { ((& $vbox showvminfo $vm --machinereadable) | Select-String '^VMState=').Line }
Set-Content $log "lab-fase1 v2 $(Get-Date -Format s)"

$py = Get-ChildItem "$env:LOCALAPPDATA\Programs\Python" -Filter python.exe -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
if ($py) { Msg "Python: $($py.FullName) $(& $py.FullName --version 2>&1)" } else { Msg "ATENCAO: Python nao encontrado em $env:LOCALAPPDATA\Programs\Python" }
Add-Content $log "Lubuntu: $(Estado 'Lubuntu')"
Add-Content $log "Debian:  $(Estado 'Debian')"

if ((& $vbox showvminfo Debian --machinereadable) -match '^nic3="hostonly"') {
  Msg "Debian ja tem a placa 3 host-only"
} else {
  if ((Estado 'Debian') -notmatch 'poweroff|saved|aborted') {
    Msg "Desligando o Debian (ACPI)"
    & $vbox controlvm Debian acpipowerbutton
    $t = 0
    while ((Estado 'Debian') -notmatch 'poweroff') {
      Start-Sleep 3; $t += 3
      if ($t -ge 240) { Msg "ERRO: o Debian nao desligou em 4 minutos. Nada foi alterado."; exit 1 }
    }
  }
  Msg "Acrescentando placa 3 (host-only)"
  $feito = $false
  for ($i = 1; $i -le 10; $i++) {
    Start-Sleep 5
    & $vbox modifyvm Debian --nic3 hostonly --hostonlyadapter3 "VirtualBox Host-Only Ethernet Adapter" 2>&1 | ForEach-Object { Add-Content $log "modifyvm($i): $_" }
    if ((& $vbox showvminfo Debian --machinereadable) -match '^nic3="hostonly"') { $feito = $true; break }
  }
  if (-not $feito) { Msg "ERRO: nao consegui acrescentar a placa (veja lab-fase1.txt). Religando o Debian sem mudanca." }
  Msg "Ligando o Debian"
  & $vbox startvm Debian --type gui 2>&1 | ForEach-Object { Add-Content $log $_ }
  if (-not $feito) { exit 1 }
}
& $vbox showvminfo Debian --machinereadable | Select-String '^(nic3|hostonlyadapter3|macaddress3)=' | ForEach-Object { Add-Content $log $_.Line }

Msg "Aguardando o SSH do Debian (ate 6 minutos)"
$ok = $false
for ($i = 0; $i -lt 120; $i++) {
  $c = New-Object Net.Sockets.TcpClient
  try { $c.Connect("127.0.0.1", 2222); $ok = $true } catch {} finally { $c.Close() }
  if ($ok) { break }
  Start-Sleep 3
}
if (-not $ok) { Msg "ERRO: SSH do Debian nao respondeu"; exit 1 }
Start-Sleep 20
Msg "Configurando 192.168.56.10 na enp0s9 (digite a senha do SSH e depois a do sudo)"
$cmd = "printf 'auto enp0s9\niface enp0s9 inet static\n    address 192.168.56.10/24\n' | sudo tee /etc/network/interfaces.d/hostonly-agente >/dev/null && (sudo ifup enp0s9 || true) && ip -br addr show enp0s9 && systemctl is-active console-n2 nginx kea-dhcp4-server named"
ssh -t -p 2222 douglas@127.0.0.1 $cmd 2>&1 | Tee-Object -FilePath $log -Append
Msg "FIM - pode me avisar"
