#!/bin/bash
# Confere a base da N1 no Debian (somente leitura) e grava a evidencia em evidencias/n1/.
# Rodar no Debian como douglas, dentro de ~/console-n2:  bash tests/integracao/verifica-base-n1.sh
# Nao imprime segredos: so diretivas de configuracao, permissoes, portas e estado dos servicos.
set -u
cd "$(dirname "$0")/../.."
mkdir -p evidencias/n1
SAIDA="evidencias/n1/verificacao-$(date +%Y%m%d-%H%M).txt"
{
echo "# Verificacao da base N1 em $(hostname) - $(date '+%d/%m/%Y %H:%M:%S %z') - commit $(git rev-parse --short HEAD)"
echo; echo "## Rede"; ip -br addr; ip route; echo; cat /etc/hostname
echo; echo "## Gerenciador de rede"; for s in NetworkManager systemd-networkd networking; do printf '%-18s %s\n' "$s" "$(systemctl is-active $s 2>/dev/null)"; done
echo; echo "## Servicos habilitados/ativos"
for s in apache2 vsftpd postfix dovecot ssh named kea-dhcp4-server nginx console-n2 chrony; do
  printf '%-18s enabled=%-8s active=%s\n' "$s" "$(systemctl is-enabled $s 2>/dev/null)" "$(systemctl is-active $s 2>/dev/null)"; done
echo; echo "## Portas em escuta"; sudo ss -lntup | awk 'NR==1 || /:(21|22|25|53|67|80|123|143|8000|8443) /' | sed 's/users:.*//'
echo; echo "## FTP (vsftpd)"; sudo grep -vE '^\s*(#|$)' /etc/vsftpd.conf; echo "user_list: $(sudo cat /etc/vsftpd.user_list 2>/dev/null | tr '\n' ' ')"
namei -l /srv/portal/arquivos; id www-data
echo; echo "## Apache"; sudo apache2ctl -S 2>&1 | head -n 8; ls /etc/apache2/conf-enabled/; sudo apache2ctl configtest 2>&1
echo; echo "## Postfix"; sudo postconf -n | grep -E '^(myhostname|mydomain|myorigin|inet_interfaces|inet_protocols|mydestination|home_mailbox|smtpd_relay_restrictions|smtpd_client_restrictions|message_size_limit) '
sudo cat /etc/postfix/clientes-n1 2>/dev/null; sudo postfix check && echo "postfix check: ok"
echo; echo "## Dovecot"; /usr/sbin/dovecot --version; sudo doveconf -n 2>/dev/null | grep -E '^(protocols|listen|ssl|mail_driver|mail_path|mail_location|auth_mechanisms|auth_allow_cleartext|ssl|mail_max_userip_connections) '
for u in aluno suporte; do echo "caixas de $u: $(sudo doveadm mailbox list -u $u 2>/dev/null | tr '\n' ' ')"; done
echo; echo "## SSH"; sudo /usr/sbin/sshd -t && echo "sshd -t: ok"; sudo /usr/sbin/sshd -T | grep -E '^(permitrootlogin|pubkeyauthentication|passwordauthentication|allowusers|maxauthtries) '
ls /etc/ssh/sshd_config.d/; ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
echo; echo "## DNS"; for n in site mail correio ns1; do printf '%-8s %s\n' "$n" "$(dig +short @192.168.100.10 $n.empresa.test)"; done; dig +short @192.168.100.10 -x 192.168.100.10
echo; echo "## DHCP (Kea)"; sudo kea-dhcp4 -t /etc/kea/kea-dhcp4.conf >/dev/null 2>&1 && echo "kea-dhcp4 -t: ok"
echo; echo "## Contas tecnicas (ids e sudo restrito)"; for u in douglas consoleops repoadm ftpuser aluno suporte; do printf '%-10s %s\n' "$u" "$(id $u 2>/dev/null)"; done
sudo -l -U consoleops 2>/dev/null | grep -E 'console-' | sed 's/^ *//'
} > "$SAIDA" 2>&1
echo "evidencia: $SAIDA ($(wc -l < "$SAIDA") linhas)"
grep -niE 'password *=|senha|PRIVATE KEY' "$SAIDA" && echo "ATENCAO: revisar possivel segredo acima" || echo "sem segredos aparentes"
