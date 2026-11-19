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

from .testehttp import testar_http


@requer_perfil("administrador", "operador", "leitor")
def pagina_http(request):
    return render(request, "painel/http.html",
                  {"perfil": perfil_do_usuario(request.user)})


@requer_perfil("administrador", "operador", "leitor")
def api_http(request):
    return JsonResponse(testar_http())
