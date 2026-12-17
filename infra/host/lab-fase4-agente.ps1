# Laboratorio virtual - Fase 4: instalar o agente no Windows (rodar no PowerShell do WINDOWS)
#   powershell -ExecutionPolicy Bypass -File "<pasta do projeto>\lab-fase4-agente.ps1"
# 1. Copia o agente para C:\Users\<voce>\lab-agente e gera o segredo compartilhado (fora do Git)
# 2. Regra de firewall: so 192.168.56.10 -> 192.168.56.1:8770 (pede confirmacao de administrador)
# 3. Inicio automatico no logon (pasta Inicializar) e inicio agora
# 4. Envia o segredo ao .env do console no Debian e testa a comunicacao (pede a senha do SSH)
$ErrorActionPreference = "Stop"
$orig  = $PSScriptRoot
$dir   = Join-Path $env:USERPROFILE "lab-agente"
$inst  = Join-Path $env:USERPROFILE "VirtualBox VMs\lab-instancias"
$py    = Get-ChildItem "$env:LOCALAPPDATA\Programs\Python" -Filter pythonw.exe -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
$log   = Join-Path $orig "lab-fase4.txt"
function Msg($t) { Write-Host "== $t ==" -ForegroundColor Cyan; Add-Content $log "== $t" }
Set-Content $log "lab-fase4 $(Get-Date -Format s)"
if (-not $py) { Msg "ERRO: pythonw.exe nao encontrado"; exit 1 }
Add-Content $log "python: $($py.FullName)"

Msg "1. Arquivos do agente em $dir"
New-Item -ItemType Directory -Force $dir, $inst | Out-Null
Copy-Item (Join-Path $orig "agente_lab.py") $dir -Force
$segArq = Join-Path $dir "segredo.txt"
if (-not (Test-Path $segArq)) {
  $b = New-Object byte[] 32; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b)
  Set-Content $segArq (($b | ForEach-Object { $_.ToString("x2") }) -join "") -NoNewline -Encoding ascii
}
icacls $segArq /inheritance:r /grant:r "$($env:USERNAME):(R,W)" | Out-Null
@"
[agente]
escuta = 192.168.56.1
porta = 8770
origens = 192.168.56.10
segredo_arquivo = $segArq
vboxmanage = C:\Program Files\Oracle\VirtualBox\VBoxManage.exe
pasta_instancias = $inst
base_vm = BASE-LINUX-v1
base_snapshot = v1
rede_hostonly = VirtualBox Host-Only Ethernet Adapter
max_registradas = 3
cpus_max = 2
memoria_min_mb = 512
memoria_max_mb = 2048
"@ | Set-Content (Join-Path $dir "agente.ini") -Encoding utf8

Msg "2. Regra de firewall (confirme a janela de administrador)"
$regra = "New-NetFirewallRule -DisplayName 'Agente laboratorio N2' -Direction Inbound -Action Allow -Protocol TCP " +
         "-LocalAddress 192.168.56.1 -LocalPort 8770 -RemoteAddress 192.168.56.10 -Program '$($py.FullName)' -Profile Any"
$cmd = "Get-NetFirewallRule -DisplayName 'Agente laboratorio N2' -ErrorAction SilentlyContinue | Remove-NetFirewallRule; $regra"
Start-Process powershell -Verb RunAs -Wait -ArgumentList "-NoProfile -Command $cmd"
Get-NetFirewallRule -DisplayName "Agente laboratorio N2" -ErrorAction SilentlyContinue | Select-Object DisplayName, Enabled, Action | Out-String | Add-Content $log

Msg "3. Inicio automatico e inicio agora"
$startup = [Environment]::GetFolderPath("Startup")
"@echo off`r`ncd /d `"$dir`"`r`nstart `"`" `"$($py.FullName)`" agente_lab.py" | Set-Content (Join-Path $startup "agente-lab-n2.cmd") -Encoding ascii
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" | Where-Object { $_.CommandLine -match 'agente_lab\.py' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Start-Process $py.FullName -ArgumentList "agente_lab.py" -WorkingDirectory $dir
$ok = $false
for ($i = 0; $i -lt 30 -and -not $ok; $i++) {
  Start-Sleep 2
  try { $c = New-Object Net.Sockets.TcpClient; $c.Connect("192.168.56.1", 8770); $ok = $true; $c.Close() } catch {}
}
Msg "Agente escutando em 192.168.56.1:8770: $ok"
if (-not $ok) {
  Get-Content (Join-Path $dir "agente.log") -Tail 20 -ErrorAction SilentlyContinue | Add-Content $log
  $pyc = Join-Path $py.DirectoryName "python.exe"
  Push-Location $dir; & $pyc -c "import agente_lab as a; a.C = a.carregar_conf(); print('configuracao ok', a.C['escuta'], a.C['porta'])" 2>&1 | Add-Content $log; Pop-Location
  Msg "ERRO: o agente nao subiu (detalhes em lab-fase4.txt)"; exit 1 }

Msg "4. Enviando o segredo ao console e testando (digite a senha do SSH)"
$seg = Get-Content $segArq -Raw
$remoto = "cd console-n2 && grep -v ^LAB_AGENTE_SEGREDO= .env > .env.novo; tr -d '\r\n' | sed 's/^/LAB_AGENTE_SEGREDO=/' >> .env.novo && echo >> .env.novo && chmod 600 .env.novo && mv .env.novo .env && pkill -9 -f 'manage[.]py runserver'; sleep 8; P=.venv/bin/python; [ -x `$P ] || P=python3; `$P manage.py shell -c 'from laboratorio import agente; print(agente.saude()); print(agente.inventario()[chr(104)+chr(111)+chr(115)+chr(116)])'"
$seg | ssh -p 2222 douglas@127.0.0.1 $remoto 2>&1 | Tee-Object -FilePath $log -Append
$seg = $null
Msg "FIM - pode me avisar"
