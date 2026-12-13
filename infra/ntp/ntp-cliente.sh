#!/bin/bash
# Executar no Lubuntu como root: sincroniza o relogio com o Debian (192.168.100.10)
echo "antes:  $(date)"
date -s "$(curl -sI http://192.168.100.10 | grep -i '^date:' | cut -d' ' -f2-)" >/dev/null
mkdir -p /etc/systemd/timesyncd.conf.d
printf '[Time]\nNTP=192.168.100.10\nFallbackNTP=\n' > /etc/systemd/timesyncd.conf.d/lab-n2.conf
systemctl unmask systemd-timesyncd >/dev/null 2>&1
timedatectl set-ntp true
systemctl restart systemd-timesyncd || echo "ATENCAO: systemd-timesyncd ausente"
sleep 6
echo "depois: $(date)"
timedatectl timesync-status 2>/dev/null | head -n 6
timedatectl | grep -E "synchronized|NTP service"
