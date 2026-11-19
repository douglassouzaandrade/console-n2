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
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
]
