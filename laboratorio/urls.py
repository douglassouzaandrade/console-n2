from django.urls import path

from . import views

urlpatterns = [
    path("laboratorio/", views.pagina, name="pagina_laboratorio"),
    path("api/lab/info/", views.api_info, name="api_lab_info"),
    path("api/lab/solicitar/", views.api_solicitar, name="api_lab_solicitar"),
    path("api/lab/<uuid:iid>/<str:acao>/", views.api_acao, name="api_lab_acao"),
]
