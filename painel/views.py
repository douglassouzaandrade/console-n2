from django.shortcuts import render
from .permissoes import requer_perfil, perfil_do_usuario

@requer_perfil("administrador", "operador", "leitor")
def visao_geral(request):
    return render(request, "painel/visao_geral.html",
                  {"perfil": perfil_do_usuario(request.user)})
