#!/bin/bash
# Prepara a imagem-base BASE-LINUX-v1 (executar como root DENTRO da base, uma unica vez).
# Origem: http://192.168.56.10/lab-n2/base-setup.sh (publicado pelo Debian do console).
# Ao final generaliza a imagem (sem machine-id, sem chaves SSH, sem historico) e desliga.
set -euo pipefail
SRV=http://192.168.56.10/lab-n2
export DEBIAN_FRONTEND=noninteractive
echo "== pacotes (desktop XFCE minimo + xrdp + SSH)"
apt-get update
apt-get install -y --no-install-recommends xfce4 xfce4-terminal mousepad thunar dbus-x11 \
  xorgxrdp xrdp openssh-server sudo curl ca-certificates ssl-cert fonts-dejavu-core xfonts-base \
  xfonts-100dpi polkitd at-spi2-core
adduser xrdp ssl-cert
echo xfce4-session > /etc/skel/.xsession
systemctl enable ssh xrdp

echo "== rede: DHCP em qualquer placa (o clone usa so a placa 1, host-only)"
cat > /etc/network/interfaces <<'NET'
source /etc/network/interfaces.d/*
auto lo
iface lo inet loopback
allow-hotplug enp0s3
iface enp0s3 inet dhcp
allow-hotplug enp0s8
iface enp0s8 inet dhcp
NET

echo "== conta tecnica 'provisor' (so chave do console, so o comando lab-personaliza)"
id provisor >/dev/null 2>&1 || useradd -m -s /bin/bash provisor
passwd -l provisor
install -d -m 700 -o provisor -g provisor /home/provisor/.ssh
printf 'restrict,from="192.168.56.10" %s\n' "$(curl -fsS $SRV/provisao.pub)" > /home/provisor/.ssh/authorized_keys
chown provisor:provisor /home/provisor/.ssh/authorized_keys
chmod 600 /home/provisor/.ssh/authorized_keys
echo 'provisor ALL=(root) NOPASSWD: /usr/local/sbin/lab-personaliza' > /etc/sudoers.d/lab-provisor
chmod 440 /etc/sudoers.d/lab-provisor
visudo -cf /etc/sudoers.d/lab-provisor
printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin no\n' > /etc/ssh/sshd_config.d/lab-n2.conf

echo "== scripts de personalizacao"
curl -fsS $SRV/lab-personaliza -o /usr/local/sbin/lab-personaliza
curl -fsS $SRV/lab-primeiro-boot -o /usr/local/sbin/lab-primeiro-boot
curl -fsS $SRV/lab-primeiro-boot.service -o /etc/systemd/system/lab-primeiro-boot.service
chmod 755 /usr/local/sbin/lab-personaliza /usr/local/sbin/lab-primeiro-boot
systemctl enable lab-primeiro-boot.service

echo "== administracao da base: labadmin via sudo; root bloqueado"
usermod -aG sudo labadmin
passwd -l root
echo "BASE-LINUX-v1 v1 preparada em $(date -Is)" > /etc/lab-n2-imagem

echo "== generalizacao"
apt-get clean
rm -rf /var/lib/apt/lists/* /var/lib/lab-n2
truncate -s0 /etc/machine-id
rm -f /var/lib/dbus/machine-id && ln -s /etc/machine-id /var/lib/dbus/machine-id
rm -f /etc/ssh/ssh_host_* /etc/xrdp/rsakeys.ini
find /var/log -type f -exec truncate -s0 {} +
rm -f /root/.bash_history /home/labadmin/.bash_history
echo "== PRONTO: a base sera desligada em 10 s"
sleep 10
systemctl poweroff
