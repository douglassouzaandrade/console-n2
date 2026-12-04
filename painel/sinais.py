import uuid

from django.contrib.auth.signals import (user_logged_in, user_logged_out,
                                         user_login_failed)
from django.dispatch import receiver

from .models import Evento
from .permissoes import perfil_do_usuario


def _ip(request):
    return request.META.get("REMOTE_ADDR") if request else None


def _gravar(usuario, perfil, acao, resultado, request, detalhe=""):
    Evento.objects.create(usuario=usuario[:150], perfil=perfil or "",
                          recurso="sessao", acao=acao, resultado=resultado,
                          correlacao=uuid.uuid4().hex, ip=_ip(request),
                          detalhe=detalhe)


@receiver(user_logged_in)
def _login(sender, request, user, **kw):
    _gravar(user.username, perfil_do_usuario(user), "login", "ok", request)


@receiver(user_logged_out)
def _logout(sender, request, user, **kw):
    if user:
        _gravar(user.username, perfil_do_usuario(user), "logout", "ok", request)


@receiver(user_login_failed)
def _falha(sender, credentials, request=None, **kw):
    # Registra so o nome informado, nunca a senha
    _gravar(str(credentials.get("username", "?")), "", "login", "falha",
            request, "credenciais invalidas")
