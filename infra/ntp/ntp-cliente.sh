#!/bin/bash
# Cliente NTP do laboratorio: sincroniza com o Debian (192.168.100.10).
# Funciona com chrony (Ubuntu 25.04+) ou com systemd-timesyncd.
SRV=192.168.100.10
echo "antes:  $(date)"
date -s "$(curl -sI http://$SRV | grep -i '^date:' | cut -d' ' -f2-)" >/dev/null
if systemctl list-unit-files chrony.service >/dev/null 2>&1 && [ -d /etc/chrony/sources.d ]; then
  echo "server $SRV iburst" > /etc/chrony/sources.d/lab-n2.sources
  # a rede do laboratorio nao tem internet: desativa os pools da Ubuntu
  for f in /etc/chrony/sources.d/ubuntu*.sources; do [ -e "$f" ] && mv "$f" "$f.off"; done
  chronyc reload sources >/dev/null
  sleep 15
  chronyc -n sources
else
  mkdir -p /etc/systemd/timesyncd.conf.d
  printf '[Time]\nNTP=%s\nFallbackNTP=\n' "$SRV" > /etc/systemd/timesyncd.conf.d/lab-n2.conf
  timedatectl set-ntp true
  systemctl restart systemd-timesyncd
  sleep 6
fi
echo "depois: $(date)"
timedatectl | grep -E "synchronized|NTP service"
