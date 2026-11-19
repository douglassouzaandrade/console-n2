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

import hashlib
from django.http import HttpResponse, HttpResponseBadRequest
from django.views.decorators.http import require_POST
from . import ftp as ftpmod


@requer_perfil("administrador", "operador", "leitor")
def pagina_arquivos(request):
    return render(request, "painel/arquivos.html",
                  {"perfil": perfil_do_usuario(request.user)})


@requer_perfil("administrador", "operador", "leitor")
def api_arquivos(request):
    try:
        return JsonResponse({"ok": True, "arquivos": ftpmod.listar()})
    except Exception:
        return JsonResponse({"ok": False, "erro": "Falha ao consultar o FTP"})


@requer_perfil("administrador", "operador")
@require_POST
def api_enviar(request):
    arq = request.FILES.get("arquivo")
    if not arq:
        return JsonResponse({"ok": False, "erro": "Selecione um arquivo"}, status=400)
    if not ftpmod.nome_valido(arq.name):
        return JsonResponse({"ok": False, "erro":
            "Nome invalido: use letras, numeros, _ ou -, e extensao pdf/txt/png/jpg/jpeg"},
            status=400)
    if arq.size > ftpmod.LIMITE:
        return JsonResponse({"ok": False, "erro": "Arquivo acima de 5 MB"}, status=400)
    dados = arq.read()
    try:
        res = ftpmod.enviar(arq.name, dados)
        # Integridade: baixa de volta e compara
        volta = ftpmod.baixar(arq.name)
        res["sha256_recuperado"] = hashlib.sha256(volta).hexdigest()
        res["integro"] = res["sha256_enviado"] == res["sha256_recuperado"]
        res["url_http"] = "http://site.empresa.test/arquivos/" + arq.name
        res["ok"] = True
        return JsonResponse(res)
    except Exception:
        return JsonResponse({"ok": False, "erro": "Falha na transferencia FTP"})


@requer_perfil("administrador", "operador", "leitor")
def baixar_arquivo(request, nome):
    if not ftpmod.nome_valido(nome):
        return HttpResponseBadRequest("Nome invalido")
    try:
        dados = ftpmod.baixar(nome)
    except Exception:
        return HttpResponse("Falha ao baixar pelo FTP", status=502)
    resp = HttpResponse(dados, content_type="application/octet-stream")
    resp["Content-Disposition"] = f'attachment; filename="{nome}"'
    return resp
