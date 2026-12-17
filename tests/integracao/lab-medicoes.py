# Medicoes do laboratorio (secao 8.3): 3 ciclos ligar -> pronto -> desligar da instancia do operador1,
# com o consumo do host (pelo agente) com a VM desligada e ligada. Roda no Debian via "manage.py shell".
# Quem executa as operacoes e o servico console-n2; este processo so pede, espera e anota.
from laboratorio import servico as s, agente
from laboratorio.models import Instancia as I
from django.contrib.auth.models import User as U
import json, statistics, time

s.acordar = lambda: None
u1 = U.objects.get(username="operador1")
inst = I.objects.filter(proprietario=u1, estado__in=("desligada", "disponivel")).order_by("-criada").first()
print("instancia:", inst.nome, inst.estado, flush=True)


def esperar(estados, limite=420):
    t0 = time.time()
    while time.time() - t0 < limite:
        inst.refresh_from_db()
        if inst.estado in estados or inst.estado == "falha":
            return time.time() - t0
        time.sleep(1)
    return None


def host(rotulo, n=3):
    amostras = []
    for _ in range(n):
        h = agente.inventario()["host"]
        amostras.append(h)
        time.sleep(2)
    cpu = statistics.mean(a.get("cpu_percent", 0) for a in amostras)
    livre = statistics.mean(a.get("memoria_livre_mb", 0) for a in amostras)
    r = {"rotulo": rotulo, "cpu_percent": round(cpu, 1), "memoria_livre_mb": round(livre),
         "memoria_total_mb": amostras[0].get("memoria_total_mb"), "disco_livre_mb": amostras[-1].get("disco_livre_mb")}
    print("  host", rotulo, r, flush=True)
    return r


if inst.estado == "disponivel":
    s.desligar(inst, u1)
    esperar(("desligada",))

ciclos = []
for n in range(1, 4):
    print(f"\n== ciclo {n}", flush=True)
    antes = host("VM desligada")
    s.iniciar(inst, u1)
    t_pronta = esperar(("disponivel",))
    inst.refresh_from_db()
    print(f"  pronta em {t_pronta:.1f} s (medido pelo console: {inst.segundos_ate_pronta} s) estado {inst.estado}", flush=True)
    time.sleep(20)                      # desktop ocioso, depois do boot
    ligada = host("VM ligada (ociosa)")
    conv = (inst.medido or {}).get("convidado", {})
    s.desligar(inst, u1)
    t_desl = esperar(("desligada",))
    print(f"  desligada em {t_desl:.1f} s", flush=True)
    ciclos.append({"ciclo": n, "pronta_s": round(t_pronta, 1), "console_pronta_s": inst.segundos_ate_pronta,
                   "desligar_s": round(t_desl, 1), "host_desligada": antes, "host_ligada": ligada,
                   "convidado": conv})

print("\n== RESUMO (3 ciclos de ligar uma instancia ja criada; perfil basico 1 vCPU / 768 MiB)")
p = [c["pronta_s"] for c in ciclos]
d = [c["desligar_s"] for c in ciclos]
dm = [c["host_desligada"]["memoria_livre_mb"] - c["host_ligada"]["memoria_livre_mb"] for c in ciclos]
dc = [c["host_ligada"]["cpu_percent"] - c["host_desligada"]["cpu_percent"] for c in ciclos]
print(f"ligar ate pronto: {p} s  -> media {statistics.mean(p):.1f} s")
print(f"desligar (ACPI):  {d} s  -> media {statistics.mean(d):.1f} s")
print(f"memoria do host consumida pela VM ligada: {dm} MB -> media {statistics.mean(dm):.0f} MB")
print(f"CPU do host a mais com a VM ociosa: {[round(x, 1) for x in dc]} pontos -> media {statistics.mean(dc):.1f}")
print("MEDICOES_JSON " + json.dumps(ciclos, ensure_ascii=False))
