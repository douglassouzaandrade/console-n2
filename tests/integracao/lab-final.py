# Teste final do laboratorio PELA API DO SITE (mesmo caminho do botao "Iniciar"), como operador1:
# liga a instancia existente, espera "disponivel", confere o catalogo atualizado pelo os-release,
# gera um acesso RDP de uso unico e deixa a instancia LIGADA para a conexao pelo Windows App.
import json, time
from django.test import Client
from django.contrib.auth.models import User as U
from laboratorio.models import Instancia as I, Imagem
from laboratorio import servico as _s
_s.acordar = lambda: None   # quem executa e o servico console-n2

op = U.objects.get(username="operador1")
c = Client(HTTP_HOST="192.168.100.10", REMOTE_ADDR="192.168.100.20"); c.force_login(op)
print("instancias do operador1:", list(I.objects.filter(proprietario=op).values_list("nome", "estado")))
inst = I.objects.filter(proprietario=op).exclude(estado__in=("excluida", "falha", "em_exclusao")).order_by("-criada").first()
t0 = time.time()
if inst is None:
    import os
    img = Imagem.objects.filter(ativa=True).first() if hasattr(Imagem, "ativa") else Imagem.objects.first()
    r = c.post("/api/lab/solicitar/", {"imagem": img.codigo, "perfil": "basico", "op_id": os.urandom(16).hex()}, secure=True)
    print("solicitar ->", r.status_code, r.json(), flush=True)
    inst = I.objects.filter(proprietario=op).order_by("-criada").first()
print("instancia:", inst.nome, inst.estado, flush=True)
if inst.estado not in ("disponivel", "solicitada", "em_criacao", "iniciando"):
    r = c.post(f"/api/lab/{inst.pk}/iniciar/", secure=True)
    print("iniciar ->", r.status_code, r.json(), flush=True)
ult = None
while time.time() - t0 < 420:
    inst.refresh_from_db()
    if (inst.estado, inst.detalhe) != ult:
        ult = (inst.estado, inst.detalhe)
        print(time.strftime("%X"), f"+{time.time()-t0:4.0f}s", inst.estado, "-", inst.detalhe, flush=True)
    if inst.estado in ("disponivel", "falha"):
        break
    time.sleep(2)
img = Imagem.objects.get(pk=inst.imagem_id)
print("\ncatalogo:", img.nome, "|", img.sistema, "| sha256", (img.sha256_disco or "-")[:16])
print("medido:", json.dumps((inst.medido or {}).get("convidado"), ensure_ascii=False))
if inst.estado == "disponivel":
    d = c.post(f"/api/lab/{inst.pk}/acesso/", secure=True).json()
    print("\nACESSO RDP (senha de teste, so desta instancia):", d.get("ip"), d.get("usuario"), d.get("senha"))
    print("RESULTADO: disponivel em", round(time.time() - t0, 1), "s. Conecte pelo Windows App e depois desligue pelo site.")
else:
    print("RESULTADO:", inst.estado, inst.detalhe)
