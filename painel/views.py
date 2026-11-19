from django.shortcuts import render
from .permissoes import requer_perfil, perfil_do_usuario

@requer_perfil("administrador", "operador", "leitor")
def visao_geral(request):
    return render(request, "painel/visao_geral.html",
                  {"perfil": perfil_do_usuario(request.user)})

from django.http import JsonResponse
from . import coleta


@requer_perfil("administrador", "operador", "leitor")
def api_metricas(request):
    try:
        dados = coleta.coletar()
        dados["historico"] = list(coleta.HISTORICO)
        dados["ok"] = True
    except Exception:
        dados = {"ok": False, "erro": "Falha ao consultar o servidor"}
    return JsonResponse(dados)
