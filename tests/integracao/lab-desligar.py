# Desliga o laboratorio ligado do operador1 (mesmo caminho do botao "Desligar") e mostra
# quem/quando excluiu o LAB-operador1-41993e (transicoes + auditoria).
import time
from django.test import Client
from django.contrib.auth.models import User as U
from laboratorio.models import Instancia as I, Transicao
from laboratorio import servico as _s
from painel.models import Evento
from django.utils.timezone import localtime
_s.acordar = lambda: None

op = U.objects.get(username="operador1")
c = Client(HTTP_HOST="192.168.100.10"); c.force_login(op)
for inst in I.objects.filter(proprietario=op, estado="disponivel"):
    print("desligar", inst.nome, "->", c.post(f"/api/lab/{inst.pk}/desligar/", secure=True).json(), flush=True)
    t0 = time.time()
    while time.time() - t0 < 120:
        inst.refresh_from_db()
        if inst.estado in ("desligada", "falha"):
            break
        time.sleep(2)
    print("  ", inst.estado, "-", inst.detalhe, f"({time.time()-t0:.0f} s)")

alvo = I.objects.filter(nome="LAB-operador1-41993e").first()
if alvo:
    print("\nhistorico de", alvo.nome)
    for t in Transicao.objects.filter(instancia=alvo).order_by("id"):
        print("  ", localtime(t.instante).strftime("%d/%m %H:%M:%S"), t.de or "-", "->", t.para, "|", t.usuario, "|", t.detalhe)
    print("auditoria:")
    for e in Evento.objects.filter(recurso__icontains=str(alvo.pk)).order_by("id"):
        print("  ", localtime(e.instante).strftime("%d/%m %H:%M:%S"), e.usuario, e.perfil, e.acao, e.resultado, e.ip, e.detalhe)
