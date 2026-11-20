import itertools
import json
import threading
import time
from collections import deque
from datetime import datetime
from functools import wraps

_LOCK = threading.Lock()
_OPS = deque(maxlen=50)
_ID = itertools.count(1)


def iniciar(usuario, nome):
    op = {"id": next(_ID), "usuario": usuario, "nome": nome,
          "estado": "andamento", "inicio": datetime.now().strftime("%H:%M:%S"),
          "duracao_ms": None, "detalhe": "", "_t": time.perf_counter()}
    with _LOCK:
        _OPS.appendleft(op)
    return op


def finalizar(op, ok, detalhe=""):
    with _LOCK:
        op["estado"] = "concluida" if ok else "falha"
        op["detalhe"] = detalhe
        op["duracao_ms"] = round((time.perf_counter() - op["_t"]) * 1000)


def listar(usuario=None):
    with _LOCK:
        return [{k: v for k, v in o.items() if k != "_t"}
                for o in _OPS if usuario is None or o["usuario"] == usuario]


def registrar_operacao(nome):
    """Registra a view como operacao: andamento -> concluida/falha."""
    def decorador(view):
        @wraps(view)
        def interna(request, *args, **kwargs):
            op = iniciar(request.user.username, nome)
            try:
                resp = view(request, *args, **kwargs)
            except Exception:
                finalizar(op, False, "Erro interno")
                raise
            ok, detalhe = resp.status_code < 400, ""
            if resp.get("Content-Type", "").startswith("application/json"):
                try:
                    d = json.loads(resp.content)
                    ok = ok and bool(d.get("ok", True)) \
                        and d.get("smtp_ok", True) is not False
                    detalhe = d.get("erro") or d.get("erro_smtp") or ""
                    if ok and d.get("copia_ok") is False:
                        detalhe = "Enviada, mas a copia em Enviados falhou"
                except ValueError:
                    pass
            finalizar(op, ok, detalhe)
            return resp
        return interna
    return decorador
