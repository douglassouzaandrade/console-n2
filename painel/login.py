import uuid
from datetime import timedelta

from django.contrib.auth.views import LoginView
from django.utils import timezone

from .models import Evento

JANELA = timedelta(minutes=5)
MAX_POR_USUARIO = 5
MAX_POR_IP = 10


def bloqueado(request, usuario):
    desde = timezone.now() - JANELA
    falhas = Evento.objects.filter(acao="login", resultado="falha", instante__gte=desde)
    ip = request.META.get("REMOTE_ADDR")
    return (falhas.filter(usuario=usuario).count() >= MAX_POR_USUARIO
            or (ip and falhas.filter(ip=ip).count() >= MAX_POR_IP))


class LoginLimitado(LoginView):
    template_name = "painel/login.html"

    def post(self, request, *args, **kwargs):
        usuario = request.POST.get("username", "")[:150]
        if bloqueado(request, usuario):
            Evento.objects.create(
                usuario=usuario, perfil="", recurso="sessao", acao="login",
                resultado="negado", correlacao=uuid.uuid4().hex,
                ip=request.META.get("REMOTE_ADDR"),
                detalhe="bloqueio temporario por tentativas")
            return self.render_to_response(
                self.get_context_data(form=self.get_form(), bloqueado=True))
        return super().post(request, *args, **kwargs)
