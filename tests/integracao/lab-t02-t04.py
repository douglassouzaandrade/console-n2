# T-VDI-02 (repeticao, cota e capacidade) e T-VDI-04 (isolamento entre usuarios) no ambiente real.
# Roda no Debian via "manage.py shell". Usa a instancia disponivel do operador1 (criada pelo lab-teste.py).
# Cria, se nao existir, o usuario de teste "operador2" (perfil operador) SEM senha utilizavel:
# ele nao consegue entrar pelo navegador; aqui a sessao e aberta com force_login so para o teste.
from laboratorio import servico as s
from laboratorio.models import Instancia as I
from painel.models import Evento
from django.contrib.auth.models import User as U, Group
from django.test import Client
import os, json

s.acordar = lambda: None
ok_geral = []


def res(teste, cond, detalhe):
    ok_geral.append(cond)
    print(("PASSOU " if cond else "FALHOU ") + teste + ": " + detalhe, flush=True)


def cliente(user):
    c = Client(HTTP_HOST="192.168.56.10")
    c.force_login(user)
    return c


u1 = U.objects.get(username="operador1")
u2 = U.objects.filter(username="operador2").first()
if u2 is None:
    u2 = U(username="operador2")
    u2.set_unusable_password()
    u2.save()
    print("criado usuario de teste operador2 (sem senha utilizavel)")
u2.groups.add(Group.objects.get(name="operador"))
leitor = U.objects.get(username="leitor1")

inst = I.objects.filter(proprietario=u1, estado="disponivel").order_by("-criada").first()
print("instancia do operador1:", inst and (inst.nome, inst.estado, inst.ip), flush=True)
antes = I.objects.count()

print("\n== T-VDI-02 repeticao, cota e capacidade")
c1 = cliente(u1)
r = c1.post("/api/lab/solicitar/", {"imagem": inst.imagem.codigo, "perfil": inst.perfil.codigo,
                                    "op_id": inst.op_id}, secure=True)
d = r.json()
res("repeticao (mesmo op_id)", r.status_code == 200 and d.get("repetida") and d.get("nome") == inst.nome,
    f"HTTP {r.status_code} {d}")
r = c1.post("/api/lab/solicitar/", {"imagem": inst.imagem.codigo, "perfil": "basico",
                                    "op_id": os.urandom(16).hex()}, secure=True)
res("cota do operador1 (1 instancia)", r.status_code == 409 and r.json().get("codigo") == "cota_excedida",
    f"HTTP {r.status_code} {r.json().get('erro')}")
c2 = cliente(u2)
r = c2.post("/api/lab/solicitar/", {"imagem": inst.imagem.codigo, "perfil": "basico",
                                    "op_id": os.urandom(16).hex()}, secure=True)
res("capacidade do host (operador2 com o host cheio)",
    r.status_code == 409 and r.json().get("codigo") == "sem_capacidade",
    f"HTTP {r.status_code} {r.json().get('erro')}")
res("nenhuma instancia nova criada", I.objects.count() == antes, f"{antes} -> {I.objects.count()}")

print("\n== T-VDI-04 isolamento entre usuarios")
for acao in ("acesso", "desligar", "excluir"):
    r = c2.post(f"/api/lab/{inst.pk}/{acao}/", secure=True)
    res(f"operador2 -> {acao} na instancia do operador1", r.status_code == 404, f"HTTP {r.status_code}")
d = c2.get("/api/lab/info/", secure=True).json()
res("operador2 nao ve a instancia na listagem", all(x["nome"] != inst.nome for x in d["instancias"]),
    f"{len(d['instancias'])} instancia(s) visiveis")
r = cliente(leitor).post("/api/lab/solicitar/", {"imagem": inst.imagem.codigo, "perfil": "basico",
                                                 "op_id": os.urandom(16).hex()}, secure=True)
res("leitor1 nao solicita", r.status_code == 403, f"HTTP {r.status_code}")
r = cliente(leitor).post(f"/api/lab/{inst.pk}/desligar/", secure=True)
res("leitor1 nao desliga", r.status_code == 403, f"HTTP {r.status_code}")
inst.refresh_from_db()
res("instancia continua disponivel", inst.estado == "disponivel", inst.estado)
neg = Evento.objects.filter(usuario__in=["operador2", "leitor1"], resultado="negado").order_by("-id")[:6]
res("negativas auditadas", len(neg) >= 5, f"{len(neg)} eventos 'negado'")
for e in neg:
    print("   ", e.instante.strftime("%d/%m %H:%M:%S"), e.usuario, e.perfil, e.recurso, e.acao, e.detalhe)

print("\nRESUMO:", sum(ok_geral), "de", len(ok_geral), "verificacoes passaram", flush=True)
