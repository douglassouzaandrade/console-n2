# Teste ponta a ponta do laboratorio (T-VDI-01): roda no Debian via "manage.py shell".
# Quem executa o provisionamento e o SERVICO do console (este script so solicita e acompanha).
from laboratorio import servico as s
from laboratorio.models import Instancia as I
from django.contrib.auth.models import User as U
import os, time

s.acordar = lambda: None          # nao cria um segundo provisionador neste processo
u = U.objects.get(username="operador1")

for i in I.objects.exclude(estado="excluida"):
    if i.estado in ("desligada", "disponivel", "falha"):
        s.excluir(i, u)
t0 = time.time()
while I.objects.exclude(estado="excluida").exists() and time.time() - t0 < 180:
    time.sleep(3)
print("instancias antigas:", list(I.objects.values_list("nome", "estado")), flush=True)

i, n = s.solicitar(u, "operador", "lubuntu2504-lxqt", "basico", os.urandom(16).hex(), "teste" * 6)
print("solicitada:", i.nome, "MAC", i.mac, flush=True)
ult = None
t0 = time.time()
while time.time() - t0 < 480:
    i.refresh_from_db()
    if (i.estado, i.detalhe) != ult:
        ult = (i.estado, i.detalhe)
        print(time.strftime("%X"), i.estado, "-", i.detalhe, flush=True)
    if i.estado in ("disponivel", "falha"):
        break
    time.sleep(2)

print("RESULTADO:", i.nome, i.estado, "IP", i.ip, "hostname", i.hostname,
      "pronta em", i.segundos_ate_pronta, "s", flush=True)
print("medido no convidado:", i.medido.get("convidado"), flush=True)
if i.estado == "disponivel":
    d = s.gerar_acesso(i, u)
    print("ACESSO RDP (senha de teste, so desta instancia):", d["ip"], d["usuario"], d["senha"], flush=True)
