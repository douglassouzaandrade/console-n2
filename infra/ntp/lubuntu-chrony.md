# Cliente NTP no Lubuntu (chrony)

- /etc/chrony/sources.d/lab-n2.sources: `server 192.168.100.10 iburst`
- /etc/chrony/sources.d/ubuntu-ntp-pools.sources renomeado para .off
  (sem internet, os pools NTS da Ubuntu deixavam a fonte local em estado "W", esperando).
- Verificado em 13/12/2026: `chronyc sources` mostra `^* 192.168.100.10` (stratum 10)
  e `timedatectl` mostra "System clock synchronized: yes".
- `apt-get update` no repositorio empresa sem aviso de data ("not valid yet").
