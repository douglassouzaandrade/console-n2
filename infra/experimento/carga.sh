#!/bin/bash
# Uso (Debian, root): carga.sh N   -> publica N pacotes pequenos + exp-grande; N=0 apenas limpa
set -euo pipefail
N="${1:?uso: carga.sh N}"
[[ "$N" =~ ^[0-9]{1,3}$ ]] || { echo "N invalido"; exit 2; }
BASE=/srv/repo-n2
CSV=/var/lib/console-repo/experimento-servidor.csv
R() { runuser -u repoadm -- /usr/bin/reprepro -b "$BASE" "$@"; }
R removefilter empresa 'Package (% exp-*)' >/dev/null 2>&1 || true
R deleteunreferenced >/dev/null 2>&1 || true
if [ "$N" -eq 0 ]; then echo "pacotes de carga removidos"; exit 0; fi
W=$(mktemp -d); chmod 755 "$W"
mk() {
  mkdir -p "$W/$1/DEBIAN" "$W/$1/usr/share/exp"
  printf 'Package: %s\nVersion: 1.0\nSection: utils\nPriority: optional\nArchitecture: all\nMaintainer: Lab <lab@empresa.test>\nDescription: pacote de carga do experimento\n' "$1" > "$W/$1/DEBIAN/control"
}
echo "gerando $N pacotes..."
for i in $(seq 1 "$N"); do
  n=$(printf 'exp-pkg-%04d' "$i")
  mk "$n"; echo "$n" > "$W/$n/usr/share/exp/$n.txt"
  dpkg-deb --build --root-owner-group "$W/$n" "$W/$n.deb" >/dev/null
done
mk exp-grande
head -c 2097152 /dev/urandom > "$W/exp-grande/usr/share/exp/dados.bin"
dpkg-deb --build --root-owner-group "$W/exp-grande" "$W/exp-grande.deb" >/dev/null
chmod 644 "$W"/*.deb
t0=$(date +%s.%N)
R includedeb empresa "$W"/*.deb >/dev/null
t1=$(date +%s.%N)
P="$BASE/dists/empresa/main/binary-amd64/Packages"
tp=$(stat -c %s "$P"); tgz=$(stat -c %s "$P.gz" 2>/dev/null || echo 0)
disco=$(du -sb "$BASE" | cut -f1)
tempo=$(awk "BEGIN{printf \"%.2f\", $t1-$t0}")
[ -f "$CSV" ] || echo "pacotes,publicacao_s,packages_bytes,packages_gz_bytes,disco_bytes" > "$CSV"
echo "$N,$tempo,$tp,$tgz,$disco" | tee -a "$CSV"
rm -rf "$W"
