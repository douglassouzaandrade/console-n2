import logging
import uuid

from .models import Evento

log = logging.getLogger(__name__)
# Telemetria automatica (polling a cada 5 s) nao e acao do usuario
IGNORAR = {"/api/metricas/", "/api/operacoes/", "/api/dhcp/info/", "/api/lab/info/"}


def registrar(request, perfil, resultado, detalhe=""):
    if request.path in IGNORAR:
        return
    try:
        rm = getattr(request, "resolver_match", None)
        Evento.objects.create(
            usuario=request.user.username,
            perfil=perfil or "",
            recurso=request.path[:200],
            acao=f"{request.method} {rm.url_name if rm else ''}"[:100],
            resultado=resultado,
            correlacao=getattr(request, "correlacao", uuid.uuid4().hex),
            ip=request.META.get("REMOTE_ADDR"),
            detalhe=detalhe[:200],
        )
    except Exception:
        log.exception("Falha ao gravar auditoria")
