#!/bin/bash
# Uso (Lubuntu, root): mede.sh N
N="${1:?uso: mede.sh N}"
L=/etc/apt/sources.list.d/empresa.list
OPT=(-o Dir::Etc::sourcelist=$L -o Dir::Etc::sourceparts=- -o APT::Get::List-Cleanup=0)
LISTAS=/var/lib/apt/lists
CSV=/home/${SUDO_USER:-douglas}/experimento-cliente.csv
tempos=()
for r in 1 2 3; do
  rm -f $LISTAS/*site.empresa.test_repo*
  t0=$(date +%s.%N); LC_ALL=C apt-get update "${OPT[@]}" > /tmp/upd.txt 2>&1; t1=$(date +%s.%N)
  tempos+=("$(awk "BEGIN{print $t1-$t0}")")
done
stats=$(printf '%s\n' "${tempos[@]}" | awk '{s+=$1; if(NR==1||$1<mn)mn=$1; if($1>mx)mx=$1} END{printf "%.3f,%.3f,%.3f", s/NR, mn, mx}')
baixado=$(grep -o 'Fetched [0-9.,]* [kMG]*B' /tmp/upd.txt | head -1 | sed 's/Fetched //')
IDX=$(ls $LISTAS/*site.empresa.test_repo*binary-amd64_Packages 2>/dev/null | head -1)
indice=$(stat -c %s "$IDX" 2>/dev/null || echo 0)
vistos=$(grep -c '^Package: exp-pkg' "$IDX" 2>/dev/null || echo 0)
apt-get clean
inst() {
  local a b
  a=$(date +%s.%N); LC_ALL=C apt-get install -y "$1" >/dev/null 2>&1; b=$(date +%s.%N)
  apt-get remove -y "$1" >/dev/null 2>&1
  awk "BEGIN{printf \"%.3f\", $b-$a}"
}
ip=$(inst exp-pkg-0001); ig=$(inst exp-grande)
[ -f "$CSV" ] || echo "pacotes,vistos_no_cliente,update_media_s,update_min_s,update_max_s,baixado,indice_bytes,instalar_pequeno_s,instalar_grande_s" > "$CSV"
echo "$N,$vistos,$stats,$baixado,$indice,$ip,$ig" | tee -a "$CSV"
chown "${SUDO_USER:-douglas}" "$CSV"
