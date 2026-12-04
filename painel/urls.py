from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

urlpatterns = [
    path("", views.visao_geral, name="visao_geral"),
    path("login/", auth_views.LoginView.as_view(
        template_name="painel/login.html"), name="login"),
    path("api/metricas/", views.api_metricas, name="api_metricas"),
    path("http/", views.pagina_http, name="pagina_http"),
    path("api/http/", views.api_http, name="api_http"),
    path("arquivos/", views.pagina_arquivos, name="pagina_arquivos"),
    path("api/arquivos/", views.api_arquivos, name="api_arquivos"),
    path("api/enviar/", views.api_enviar, name="api_enviar"),
    path("baixar/<str:nome>/", views.baixar_arquivo, name="baixar_arquivo"),
    path("email/", views.pagina_email, name="pagina_email"),
    path("api/email/listar/", views.api_email_listar, name="api_email_listar"),
    path("api/email/ler/", views.api_email_ler, name="api_email_ler"),
    path("api/email/enviar/", views.api_email_enviar, name="api_email_enviar"),
    path("ssh/", views.pagina_ssh, name="pagina_ssh"),
    path("api/ssh/info/", views.api_ssh_info, name="api_ssh_info"),
    path("api/ssh/alterar/", views.api_ssh_alterar, name="api_ssh_alterar"),
    path("api/ssh/restaurar/", views.api_ssh_restaurar, name="api_ssh_restaurar"),
    path("logs/", views.pagina_logs, name="pagina_logs"),
    path("api/logs/", views.api_logs, name="api_logs"),
    path("api/operacoes/", views.api_operacoes, name="api_operacoes"),
    path("auditoria/", views.pagina_auditoria, name="pagina_auditoria"),
    path("servicos/", views.pagina_servicos, name="pagina_servicos"),
    path("api/servicos/acao/", views.api_servico_acao, name="api_servico_acao"),
    path("api/tarefa/<uuid:tid>/", views.api_tarefa, name="api_tarefa"),
    path("config/", views.pagina_config, name="pagina_config"),
    path("api/config/info/", views.api_config_info, name="api_config_info"),
    path("api/config/aplicar/", views.api_config_aplicar, name="api_config_aplicar"),
    path("api/config/restaurar/", views.api_config_restaurar, name="api_config_restaurar"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
]
