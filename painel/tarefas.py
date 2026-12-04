import logging
import threading
import time
import uuid
from datetime import timedelta

from django.db import close_old_connections
from django.utils import timezone

from . import coleta, ssh as sshmod
from .models import Evento, Tarefa

log = logging.getLogger(__name__)
_LOCK = threading.Lock()
ESPERADO = {"start": "ativo", "restart": "ativo", "stop": "inativo"}
ATIVAS = ("solicitada", "em_execucao")


class Ocupado(Exception):
    pass


def _unidade_porta(servico):
    for u, _, _, porta in coleta.SERVICOS:
        if u == servico:
            return u, porta
    raise ValueError("Servico invalido")


def expirar_pendentes():
    """Tarefa presa (por exemplo, backend reiniciado) vira resultado desconhecido."""
    limite = timezone.now() - timedelta(minutes=2)
    Tarefa.objects.filter(estado__in=ATIVAS, criada__lt=limite).update(
        estado="desconhecido", finalizada=timezone.now(),
        detalhe="Sem confirmacao: reconcilie o estado antes de repetir")


def solicitar(usuario, perfil, servico, acao, correlacao):
    if servico not in sshmod.SERVICOS_CTL or acao not in sshmod.ACOES_SERVICO:
        raise ValueError("Acao ou servico invalido")
    expirar_pendentes()
    with _LOCK:
        if Tarefa.objects.filter(servico=servico, estado__in=ATIVAS).exists():
            raise Ocupado()
        t = Tarefa.objects.create(usuario=usuario, perfil=perfil, servico=servico,
                                  acao=acao, correlacao=correlacao)
    threading.Thread(target=_executar, args=(t.id,), daemon=True).start()
    return t


def _confirmar(servico, acao):
    unidade, porta = _unidade_porta(servico)
    esperado = ESPERADO[acao]
    for _ in range(10):
        estado = coleta.estado_servico(unidade)
        if estado == esperado and (esperado == "inativo" or coleta.porta_aberta(porta)):
            return True
        time.sleep(0.7)
    return False


def _finalizar(t, estado, detalhe):
    t.estado, t.detalhe, t.finalizada = estado, detalhe[:200], timezone.now()
    t.save()
    Evento.objects.create(
        usuario=t.usuario, perfil=t.perfil, recurso=f"servico/{t.servico}",
        acao=f"tarefa {t.acao}", resultado="ok" if estado == "concluida" else "falha",
        correlacao=t.correlacao, detalhe=f"tarefa {str(t.id)[:8]}: {estado}")


def _executar(tid):
    close_old_connections()
    try:
        t = Tarefa.objects.get(pk=tid)
        t.estado = "em_execucao"
        t.save()
        try:
            r = sshmod.executar_servico(t.acao, t.servico)
        except Exception:
            log.exception("Falha na execucao remota")
            # Pode ter executado: reconcilia antes de concluir
            if _confirmar(t.servico, t.acao):
                _finalizar(t, "concluida", "Confirmado por reconciliacao")
            else:
                _finalizar(t, "desconhecido",
                           "Sem resposta do executor; reconcilie antes de repetir")
            return
        if r["codigo"] != 0:
            _finalizar(t, "falha", "O servidor recusou ou falhou ao executar")
        elif _confirmar(t.servico, t.acao):
            _finalizar(t, "concluida", "Estado e porta confirmados")
        else:
            _finalizar(t, "falha", "Estado esperado nao confirmado apos a execucao")
    except Exception:
        log.exception("Erro no executor")
    finally:
        close_old_connections()
