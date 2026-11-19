from functools import wraps
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

def perfil_do_usuario(user):
    if user.is_superuser or user.groups.filter(name="administrador").exists():
        return "administrador"
    if user.groups.filter(name="operador").exists():
        return "operador"
    if user.groups.filter(name="leitor").exists():
        return "leitor"
    return None

def requer_perfil(*perfis):
    """Checa o perfil no backend. Ocultar botao nao basta."""
    def decorador(view):
        @wraps(view)
        @login_required
        def interna(request, *args, **kwargs):
            if perfil_do_usuario(request.user) not in perfis:
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return interna
    return decorador
