#!/bin/bash
# Cliente do experimento do servico 24 (executar no Lubuntu como root).
# Espera cada rodada publicada pelo servidor (pronto-N), mede e avisa (feito-N).
export LC_NUMERIC=C
S=http://192.168.100.10/lab
# Sincroniza o relogio com o servidor (o InRelease assinado depende da data)
date -s "$(curl -sI http://192.168.100.10 | grep -i '^date:' | cut -d' ' -f2-)" >/dev/null
L=/etc/apt/sources.list.d/empresa.list
OPT=(-o Dir::Etc::sourcelist=$L -o Dir::Etc::sourceparts=- -o APT::Get::List-Cleanup=0)
U=${SUDO_USER:-douglas}; CSV=/home/$U/experimento-cliente.csv
echo "pacotes,vistos_no_cliente,update_media_s,update_min_s,update_max_s,indice_bytes,instalar_pequeno_s,pequeno_instalado,instalar_grande_s,grande_instalado" > $CSV
inst() {
  local a b ok
  a=$(date +%s.%N); LC_ALL=C apt-get install -y -o DPkg::Lock::Timeout=120 "$1" > /tmp/inst-$1.txt 2>&1; b=$(date +%s.%N)
  dpkg -s "$1" >/dev/null 2>&1 && ok=sim || ok=nao
  apt-get remove -y "$1" >/dev/null 2>&1
  printf "%.3f,%s" "$(awk "BEGIN{print $b-$a}")" "$ok"
}
for n in 10 50 100 200; do
  echo "aguardando a rodada $n..."
  until curl -sfo /dev/null $S/pronto-$n; do sleep 2; done
  sleep 3
  ts=()
  for r in 1 2 3; do
    rm -f /var/lib/apt/lists/*site.empresa.test_repo*
    a=$(date +%s.%N); LC_ALL=C apt-get update "${OPT[@]}" > /tmp/upd.txt 2>&1; b=$(date +%s.%N)
    ts+=("$(awk "BEGIN{print $b-$a}")")
  done
  grep -E "not valid|^E:" /tmp/upd.txt && echo "ATENCAO: erro no update da rodada $n"
  st=$(printf '%s\n' "${ts[@]}" | awk '{s+=$1; if(NR==1||$1<mn)mn=$1; if($1>mx)mx=$1} END{printf "%.3f,%.3f,%.3f", s/NR, mn, mx}')
  IDX=$(ls /var/lib/apt/lists/*site.empresa.test_repo*binary-amd64_Packages 2>/dev/null | head -1)
  vis=$(grep -c '^Package: exp-pkg' "$IDX" 2>/dev/null || echo 0)
  idx=$(stat -c %s "$IDX" 2>/dev/null || echo 0)
  apt-get clean
  ip=$(inst exp-pkg-0001); ig=$(inst exp-grande)
  echo "$n,$vis,$st,$idx,$ip,$ig" | tee -a $CSV
  curl -so /dev/null $S/feito-$n
done
echo "=== RESULTADO CLIENTE ==="; cat $CSV
