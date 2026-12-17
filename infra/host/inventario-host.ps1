# Inventario do computador fisico para o laboratorio virtual (secao 8.3.1, passo 1)
# Somente leitura: nao altera nada. Gera inventario-host.txt na mesma pasta.
$saida = Join-Path $PSScriptRoot "inventario-host.txt"
$vbox = "C:\Program Files\Oracle\VirtualBox\VBoxManage.exe"
function T($t) { "`n===== $t =====" }
& {
  T "Data"; Get-Date -Format "yyyy-MM-dd HH:mm:ss zzz"
  T "Sistema"; (Get-CimInstance Win32_OperatingSystem | Select-Object Caption, Version, OSArchitecture | Format-List | Out-String).Trim()
  T "CPU"; (Get-CimInstance Win32_Processor | Select-Object Name, NumberOfCores, NumberOfLogicalProcessors, VirtualizationFirmwareEnabled | Format-List | Out-String).Trim()
  T "Memoria (GiB)"
  $os = Get-CimInstance Win32_OperatingSystem
  "Total: {0:N2}  Livre: {1:N2}" -f ($os.TotalVisibleMemorySize/1MB), ($os.FreePhysicalMemory/1MB)
  T "Discos (GiB)"
  Get-PSDrive -PSProvider FileSystem | ForEach-Object { "{0}: usado {1:N1}  livre {2:N1}" -f $_.Name, ($_.Used/1GB), ($_.Free/1GB) }
  T "VirtualBox"; & $vbox --version
  T "VMs registradas"; & $vbox list vms
  T "VMs em execucao"; & $vbox list runningvms
  T "Detalhes das VMs"
  & $vbox list vms | ForEach-Object {
    if ($_ -match '^"(.+)" \{(.+)\}$') {
      $n = $matches[1]
      "--- $n"
      & $vbox showvminfo $n --machinereadable | Select-String -Pattern '^(memory|cpus|VMState|nic\d|hostonlyadapter\d|intnet\d|macaddress\d|CfgFile|"SATA[^"]*-0-0")=' | ForEach-Object { $_.Line }
    }
  }
  T "Redes host-only"; & $vbox list hostonlyifs
  T "Servidores DHCP do VirtualBox"; & $vbox list dhcpservers
  T "Redes internas"; & $vbox list intnets
  T "Processos do VirtualBox (MiB de memoria)"
  Get-Process VirtualBoxVM, VBoxHeadless, VBoxSVC, VirtualBox -ErrorAction SilentlyContinue | ForEach-Object { "{0,-16} {1,8:N0}" -f $_.ProcessName, ($_.WorkingSet64/1MB) }
  T "Python"
  foreach ($c in "py", "python", "python3") { $p = Get-Command $c -ErrorAction SilentlyContinue; if ($p) { "$c -> $($p.Source)"; try { & $c --version } catch {} } }
  T "Usuario"; whoami
} *>&1 | Out-File -FilePath $saida -Encoding utf8
Write-Host "Pronto: $saida"
