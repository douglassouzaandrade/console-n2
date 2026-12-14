#!/bin/bash
# Prepara a imagem-base BASE-LINUX-v1 a partir de um clone completo do Lubuntu 25.04 do
# laboratorio (a rede da empresa e lenta para baixar uma distribuicao inteira; so o xrdp e
# o servidor SSH sao baixados, poucos MB). Executar como root DENTRO da base, uma unica vez:
#   curl -fsS http://192.168.56.10/lab-n2/base-setup.sh | sudo bash
# Ao final generaliza a imagem (sem machine-id, chaves SSH, historico, conexoes) e desliga.
set -euo pipefail
SRV=http://192.168.56.10/lab-n2
export DEBIAN_FRONTEND=noninteractive
baixar() { curl -fsS "$SRV/$1" -o "$2"; }

echo "== baixando os arquivos do laboratorio (antes de mexer na rede)"
TMP=$(mktemp -d)
for f in provisao.pub lab-personaliza lab-primeiro-boot lab-primeiro-boot.service; do baixar "$f" "$TMP/$f"; done

echo "== apt: remove o repositorio da empresa (inalcancavel pela NAT) e instala xrdp + SSH"
rm -f /etc/apt/sources.list.d/empresa.list /etc/apt/keyrings/empresa.gpg
apt-get update
apt-get install -y --no-install-recommends xrdp xorgxrdp openssh-server ssl-cert
adduser xrdp ssl-cert
echo startlxqt > /etc/skel/.xsession
systemctl enable ssh xrdp
systemctl set-default multi-user.target   # sem tela de login local: a sessao e so remota (economiza RAM)

echo "== conta tecnica 'provisor' (so chave do console, so o comando lab-personaliza)"
id provisor >/dev/null 2>&1 || useradd -m -s /bin/bash provisor
passwd -l provisor
install -d -m 700 -o provisor -g provisor /home/provisor/.ssh
printf 'restrict,from="192.168.56.10" %s\n' "$(cat "$TMP/provisao.pub")" > /home/provisor/.ssh/authorized_keys
chown provisor:provisor /home/provisor/.ssh/authorized_keys
chmod 600 /home/provisor/.ssh/authorized_keys
echo 'provisor ALL=(root) NOPASSWD: /usr/local/sbin/lab-personaliza' > /etc/sudoers.d/lab-provisor
chmod 440 /etc/sudoers.d/lab-provisor
visudo -cf /etc/sudoers.d/lab-provisor
printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin no\n' > /etc/ssh/sshd_config.d/lab-n2.conf
install -m 755 "$TMP/lab-personaliza" /usr/local/sbin/lab-personaliza
install -m 755 "$TMP/lab-primeiro-boot" /usr/local/sbin/lab-primeiro-boot
install -m 644 "$TMP/lab-primeiro-boot.service" /etc/systemd/system/lab-primeiro-boot.service
systemctl enable lab-primeiro-boot.service

echo "== relogio: NTP do Debian pela rede host-only"
[ -d /etc/chrony/sources.d ] && echo "server 192.168.56.10 iburst" > /etc/chrony/sources.d/lab-n2.sources

echo "== rede: DHCP em qualquer placa en* (o clone usa so a placa 1, host-only)"
mkdir -p /root/netplan-original
mv /etc/netplan/*.yaml /root/netplan-original/ 2>/dev/null || true
cat > /etc/netplan/01-lab-n2.yaml <<'NET'
network:
  version: 2
  renderer: NetworkManager
  ethernets:
    todas:
      match:
        name: "en*"
      dhcp4: true
NET
chmod 600 /etc/netplan/01-lab-n2.yaml
rm -f /etc/NetworkManager/system-connections/*

echo "BASE-LINUX-v1 v1 (Lubuntu 25.04 + LXQt + xrdp) preparada em $(date -Is)" > /etc/lab-n2-imagem

echo "== generalizacao"
rm -rf /home/douglas/.mozilla /home/douglas/snap/firefox /home/douglas/.cache /home/douglas/.ssh \
       /home/douglas/.bash_history /root/.bash_history /var/lib/lab-n2 "$TMP"
apt-get clean
rm -rf /var/lib/apt/lists/*
truncate -s0 /etc/machine-id
rm -f /var/lib/dbus/machine-id && ln -s /etc/machine-id /var/lib/dbus/machine-id
rm -f /etc/ssh/ssh_host_* /etc/xrdp/rsakeys.ini
journalctl --rotate >/dev/null 2>&1 || true
journalctl --vacuum-time=1s >/dev/null 2>&1 || true
find /var/log -type f -name "*.log" -exec truncate -s0 {} +
sync
echo "== PRONTO: a base sera desligada em 10 s"
sleep 10
systemctl poweroff
