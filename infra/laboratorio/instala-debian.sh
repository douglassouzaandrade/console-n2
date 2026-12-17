#!/bin/bash
# Instala o modulo Laboratorio virtual no Debian do console (rodar como douglas).
#   bash lab-fase3-debian.sh        (o pacote lab-console.tar.gz deve estar na mesma pasta: ~)
# 1. confere que o repositorio esta limpo e aplica o pacote de codigo
# 2. cria a chave de provisionamento (fora do Git) e publica os arquivos da imagem-base
# 3. nginx tambem na rede host-only (o host fisico acessa o console como terminal)
# 4. migra o banco, roda os testes, reinicia o console e faz o commit
set -euo pipefail
APP=~/console-n2
PAC=~/lab-console.tar.gz
cd "$APP"
echo "== 1. codigo"
if [ -n "$(git status --porcelain)" ] && [ ! -d laboratorio ]; then
  echo "ERRO: ha alteracoes nao commitadas em $APP; nada foi feito"; git status --short; exit 1
fi
tar xzf "$PAC" -C "$APP"
git status --short

echo "== 2. chave de provisionamento e arquivos da imagem-base"
mkdir -p chaves && chmod 700 chaves
[ -f chaves/lab_provisao_ed25519 ] || ssh-keygen -q -t ed25519 -N "" -C "console-n2-provisao" -f chaves/lab_provisao_ed25519
grep -q '^LAB_PROVISAO_KEY=' .env || echo "LAB_PROVISAO_KEY=$APP/chaves/lab_provisao_ed25519" >> .env
grep -q '^LAB_AGENTE_URL=' .env || echo "LAB_AGENTE_URL=http://192.168.56.1:8770" >> .env
sudo install -d -m 755 /var/www/html/lab-n2
sudo install -m 644 infra/laboratorio/base-setup.sh infra/laboratorio/lab-personaliza \
  infra/laboratorio/lab-primeiro-boot infra/laboratorio/lab-primeiro-boot.service /var/www/html/lab-n2/
sudo install -m 644 chaves/lab_provisao_ed25519.pub /var/www/html/lab-n2/provisao.pub
curl -fsS -o /dev/null -w "publicado: HTTP %{http_code} em 192.168.56.10\n" http://192.168.56.10/lab-n2/base-setup.sh

echo "== 3. nginx tambem em 192.168.56.10:8443"
CONF=$(grep -rl --include="*" "listen 192.168.100.10:8443" /etc/nginx/conf.d /etc/nginx/sites-enabled /etc/nginx/sites-available 2>/dev/null | head -n 1)
[ -n "$CONF" ] || { echo "ERRO: configuracao do nginx com 192.168.100.10:8443 nao encontrada"; exit 1; }
echo "nginx: $CONF"
if ! grep -q "192.168.56.10:8443" "$CONF"; then
  sudo cp "$CONF" "/var/backups/$(basename "$CONF").$(date +%Y%m%d%H%M%S)"
  sudo sed -i '0,/listen 192.168.100.10:8443\(.*\);/s//listen 192.168.100.10:8443\1;\n    listen 192.168.56.10:8443\1;/' "$CONF"
fi
if ! grep -q "error_page 497" "$CONF"; then
  # http:// na porta 8443 (erro 497 do nginx) vira redirecionamento para https://
  sudo sed -i '0,/listen 192.168.100.10:8443\(.*\);/s//listen 192.168.100.10:8443\1;\n    error_page 497 =301 https:\/\/$host:$server_port$request_uri;/' "$CONF"
fi
grep -n "listen\|error_page 497" "$CONF" | head -n 8
sudo nginx -t && sudo systemctl reload nginx

echo "== 3b. NTP do Debian tambem para a rede host-only (desktops do laboratorio)"
if [ -f /etc/chrony/conf.d/lab-n2.conf ] && ! grep -q "192.168.56.0/24" /etc/chrony/conf.d/lab-n2.conf; then
  echo "allow 192.168.56.0/24" | sudo tee -a /etc/chrony/conf.d/lab-n2.conf >/dev/null
  sudo systemctl restart chrony
fi

echo "== 3c. relogio do Debian pela hora do host (volta de estado salvo)"
sudo install -m 755 infra/laboratorio/lab-relogio-host /usr/local/sbin/lab-relogio-host
sudo install -m 644 infra/laboratorio/lab-relogio-host.service infra/laboratorio/lab-relogio-host.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now lab-relogio-host.timer
sudo systemctl start lab-relogio-host.service
journalctl -u lab-relogio-host.service -n 1 --no-pager -o cat

echo "== 3e. scripts restritos do console (DNS, logs, servicos, DHCP)"
git diff --stat -- painel/ infra/sbin/ | tail -n 12
for f in console-dns console-logs console-servico console-dhcp console-config; do
  if ! sudo cmp -s "infra/sbin/$f" "/usr/local/sbin/$f"; then
    sudo cp -p "/usr/local/sbin/$f" "/var/backups/$f.$(date +%Y%m%d%H%M%S)" 2>/dev/null || true
    sudo diff -u "/usr/local/sbin/$f" "infra/sbin/$f" | head -n 40 || true
    sudo install -o root -g root -m 755 "infra/sbin/$f" "/usr/local/sbin/$f"
    echo "$f atualizado (copia anterior em /var/backups)"
  else
    echo "$f ja atualizado"
  fi
done

Z=/etc/bind/zones/db.empresa.test
if sudo grep -qE '^regr[0-9]{6}IN[[:space:]]' "$Z"; then
  # sobra do bug do nome >= 8 caracteres colado ao "IN" (registro de teste invisivel ao painel)
  sudo cp -p "$Z" "/var/backups/db.empresa.test.$(date +%Y%m%d%H%M%S)"
  sudo sed -i -E '/^regr[0-9]{6}IN[[:space:]]/d' "$Z"
  sudo named-checkzone empresa.test "$Z" | tail -n 1 && sudo systemctl reload named && echo "zona: registro de teste quebrado removido"
fi

sudo -l -U consoleops 2>/dev/null | grep -E "console-(config|servico)" | head -n 4 || true

echo "== 3d. impressao digital do disco da imagem-base (calculada no Windows)"
if [ -f ~/base-sha256.txt ]; then
  read -r SHA MB < <(tr -d "\r" < ~/base-sha256.txt)
  PY0=.venv/bin/python; [ -x "$PY0" ] || PY0=python3
  "$PY0" manage.py shell -c "from laboratorio.models import Imagem as I; n=I.objects.filter(vm_base='BASE-LINUX-v1').update(sha256_disco='$SHA'.lower()[:64], disco_mb=int('$MB')); print('imagem atualizada:', n, '$SHA'[:16], '$MB MB')"
fi

echo "== 4. banco, testes e reinicio"
PY=.venv/bin/python; [ -x "$PY" ] || PY=python3
"$PY" manage.py migrate --noinput | tail -n 4
"$PY" manage.py test laboratorio 2>&1 | tail -n 4
sudo systemctl restart console-n2
sleep 4
curl -sk -o /dev/null -w "console: HTTP %{http_code} em https://192.168.56.10:8443/laboratorio/\n" https://192.168.56.10:8443/laboratorio/
git add -A
git commit -q -m "${MSG:-Laboratorio: provisionador inicia junto com o console; consulta tolerante durante o startvm}" || echo "(nada novo para commit)"
git log -1 --oneline
echo "== FIM"
