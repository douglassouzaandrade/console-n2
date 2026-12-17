# T-VDI-03: agente do host fora do ar no meio de uma operacao, e retomada.
# Roda no Debian via "manage.py shell" DEPOIS de parar o agente no Windows.
# O script pede o desligamento da instancia do operador1, mostra que a operacao fica
# "aguardando o agente" (sem falhar nem duplicar), e espera ate 6 min o agente voltar.
# Quem executa a operacao e o servico console-n2 (este processo so pede e acompanha).
from laboratorio import servico as s, agente
from laboratorio.models import Instancia as I, Transicao
from django.contrib.auth.models import User as U
import time

s.acordar = lambda: None
u1 = U.objects.get(username="operador1")
inst = I.objects.filter(proprietario=u1, estado="disponivel").order_by("-criada").first()
print("instancia:", inst.nome, inst.estado, inst.ip, flush=True)

try:
    agente.saude()
    print("ATENCAO: o agente ainda responde; pare o agente antes (PowerShell do host: Stop-Process do agente) e rode de novo.")
    raise SystemExit
except (agente.AgenteIndisponivel, agente.ResultadoDesconhecido) as e:
    print("agente fora do ar, como esperado:", type(e).__name__, e, flush=True)

t0 = time.time()
s.desligar(inst, u1)
print(time.strftime("%X"), "desligamento pedido com o agente fora do ar", flush=True)
ult, aviso, voltou = None, False, None
while time.time() - t0 < 420:
    inst.refresh_from_db()
    if (inst.estado, inst.detalhe) != ult:
        ult = (inst.estado, inst.detalhe)
        print(time.strftime("%X"), f"+{time.time() - t0:5.0f}s", inst.estado, "-", inst.detalhe, flush=True)
    if not aviso and time.time() - t0 > 30:
        aviso = True
        print("\n>>> AGORA RELIGUE O AGENTE (PowerShell do host: agente-lab-n2.cmd) <<<\n", flush=True)
    if voltou is None and aviso:
        try:
            agente.saude()
            voltou = time.time()
            print(time.strftime("%X"), f"+{voltou - t0:5.0f}s", "agente respondeu de novo", flush=True)
        except Exception:
            pass
    if inst.estado in ("desligada", "falha"):
        break
    time.sleep(3)

print("\nRESULTADO T-VDI-03:", inst.nome, inst.estado, "-", inst.detalhe)
if voltou:
    print(f"retomada: {time.time() - voltou:.0f} s depois de o agente voltar; total {time.time() - t0:.0f} s")
vms = [v for v in (agente.inventario().get("instancias") or []) if v.get("nome", "").startswith("LAB-")]
print("VMs LAB- no host:", [(v.get("nome"), v.get("estado_vbox")) for v in vms])
print("sem duplicidade:", len([v for v in vms if v.get("nome") == inst.nome]) == 1)
print("transicoes:")
for t in Transicao.objects.filter(instancia=inst).order_by("id")[:12]:
    print("   ", t.instante.strftime("%H:%M:%S"), t.de or "-", "->", t.para, "|", t.usuario, "|", t.detalhe)
print("PASSOU" if inst.estado == "desligada" else "FALHOU", "T-VDI-03")
