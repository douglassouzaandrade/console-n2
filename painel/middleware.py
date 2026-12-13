import os
import time
import uuid

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import reverse

INATIVIDADE = int(os.environ.get("SESSAO_INATIVIDADE_S", 15 * 60))
ABSOLUTO = int(os.environ.get("SESSAO_ABSOLUTA_S", 8 * 3600))
AUTOMATICAS = ("/api/metricas/", "/api/operacoes/", "/api/lab/info/")


class IpDoProxy:
    """Atras do nginx (so localhost conecta), usa o IP real do cliente."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.META.get("REMOTE_ADDR") == "127.0.0.1":
            xff = request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[-1].strip()
            if xff:
                request.META["REMOTE_ADDR"] = xff
        return self.get_response(request)


class ExpiracaoSessao:
    """Expira por inatividade e por tempo absoluto, antes de executar a view."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            agora = time.time()
            s = request.session
            inicio = s.setdefault("inicio", agora)
            ultima = s.get("ultima", agora)
            motivo = ("inatividade" if agora - ultima > INATIVIDADE
                      else "tempo maximo" if agora - inicio > ABSOLUTO else None)
            if motivo:
                from .models import Evento
                from .permissoes import perfil_do_usuario
                Evento.objects.create(
                    usuario=request.user.username,
                    perfil=perfil_do_usuario(request.user) or "",
                    recurso="sessao", acao="sessao expirada", resultado="ok",
                    correlacao=uuid.uuid4().hex,
                    ip=request.META.get("REMOTE_ADDR"), detalhe=motivo)
                s.flush()
                if request.path.startswith("/api/"):
                    return JsonResponse({"ok": False, "erro": "Sessao expirada"}, status=401)
                return redirect(reverse("login") + "?expirada=1")
            if request.path not in AUTOMATICAS and not request.path.startswith("/static/"):
                s["ultima"] = agora
        return self.get_response(request)
