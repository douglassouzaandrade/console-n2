import sys

from django.apps import AppConfig


class LaboratorioConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "laboratorio"
    verbose_name = "Laboratório virtual"

    def ready(self):
        # No servidor do console (runserver/gunicorn), o provisionador sobe junto com o processo,
        # para retomar tarefas pendentes depois de um reinicio mesmo sem ninguem abrir a pagina.
        if any(a in sys.argv for a in ("runserver",)) or "gunicorn" in sys.argv[0]:
            from . import servico
            servico.acordar()
