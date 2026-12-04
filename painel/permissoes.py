import uuid
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from . import auditoria


def perfil_do_usuario(user):
    if user.is_superuser or user.groups.filter(name="administrador").exists():
        return "administrador"
    if user.groups.filter(name="operador").exists():
        return "operador"
    if user.groups.filter(name="leitor").exists():
        return "leitor"
    return None


def requer_perfil(*perfis):
    """Autoriza no backend e audita cada requisicao."""
    def decorador(view):
        @wraps(view)
        @login_required
        def interna(request, *args, **kwargs):
            perfil = perfil_do_usuario(request.user)
            request.correlacao = uuid.uuid4().hex
            if perfil not in perfis:
                auditoria.registrar(request, perfil, "negado", "perfil insuficiente")
                raise PermissionDenied
            try:
                resp = view(request, *args, **kwargs)
            except Exception:
                auditoria.registrar(request, perfil, "falha", "erro interno")
                raise
            ok = resp.status_code < 400
            auditoria.registrar(request, perfil, "ok" if ok else "falha",
                                f"HTTP {resp.status_code}")
            return resp
        return interna
    return decorador
