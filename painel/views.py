from .operacoes import registrar_operacao, listar as _listar_ops
from django.shortcuts import render
from .permissoes import requer_perfil, perfil_do_usuario
from django.utils.timezone import localtime as _tz_local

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
@registrar_operacao("Teste HTTP")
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
@registrar_operacao("FTP: envio de arquivo")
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
@registrar_operacao("FTP: download")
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

import re as _re
from . import correio

_EMAIL_DEST = _re.compile(r"^(aluno|suporte)@empresa\.test$")


def _caixa_negada(request, conta):
    """Conta valida mas nao atribuida ao usuario: nega e audita (sem revelar conteudo)."""
    if conta in correio.contas_do_usuario(request.user):
        return None
    from . import auditoria
    auditoria.registrar(request, perfil_do_usuario(request.user), "negado",
                        f"caixa {conta} nao atribuida ao usuario")
    return JsonResponse({"ok": False, "erro": "Caixa nao atribuida ao seu usuario"}, status=403)


@requer_perfil("administrador", "operador", "leitor")
def pagina_email(request):
    return render(request, "painel/email.html",
                  {"perfil": perfil_do_usuario(request.user),
                   "contas": correio.contas_do_usuario(request.user)})


@requer_perfil("administrador", "operador", "leitor")
def api_email_estado(request):
    """Postfix (SMTP) e Dovecot (IMAP) separados: estado, porta e fila do Postfix."""
    from . import coleta
    fila = sshmod.fila_postfix()
    return JsonResponse({"ok": True, "servicos": [
        {"unidade": "postfix", "nome": "Postfix", "papel": "SMTP · envio e entrega", "porta": 25,
         "estado": coleta.estado_servico("postfix"), "responde": coleta.porta_aberta(25),
         "fila": fila},
        {"unidade": "dovecot", "nome": "Dovecot", "papel": "IMAP · leitura das caixas", "porta": 143,
         "estado": coleta.estado_servico("dovecot"), "responde": coleta.porta_aberta(143)},
    ]})


@requer_perfil("administrador", "operador", "leitor")
def api_email_listar(request):
    conta = request.GET.get("conta", "")
    pasta = request.GET.get("pasta", "INBOX")
    if not correio.conta_valida(conta) or pasta not in ("INBOX", "ENVIADOS"):
        return JsonResponse({"ok": False, "erro": "Parametros invalidos"}, status=400)
    negada = _caixa_negada(request, conta)
    if negada:
        return negada
    try:
        dados = correio.listar(conta, pasta)
        return JsonResponse({"ok": True, **dados})
    except Exception:
        return JsonResponse({"ok": False, "erro": "Falha ao consultar o IMAP"})


@requer_perfil("administrador", "operador", "leitor")
def api_email_ler(request):
    conta = request.GET.get("conta", "")
    pasta = request.GET.get("pasta", "INBOX")
    uid = request.GET.get("uid", "")
    if (not correio.conta_valida(conta) or pasta not in ("INBOX", "ENVIADOS")
            or not uid.isdigit()):
        return JsonResponse({"ok": False, "erro": "Parametros invalidos"}, status=400)
    negada = _caixa_negada(request, conta)
    if negada:
        return negada
    try:
        m = correio.ler(conta, uid, pasta)
        if m is None:
            return JsonResponse({"ok": False, "erro": "Mensagem nao encontrada"})
        return JsonResponse({"ok": True, **m})
    except Exception:
        return JsonResponse({"ok": False, "erro": "Falha ao consultar o IMAP"})


@requer_perfil("administrador", "operador")
@require_POST
@registrar_operacao("E-mail: envio")
def api_email_enviar(request):
    conta = request.POST.get("conta", "")
    destino = request.POST.get("destino", "").strip()
    assunto = request.POST.get("assunto", "").strip()
    corpo = request.POST.get("corpo", "")
    if not correio.conta_valida(conta):
        return JsonResponse({"ok": False, "erro": "Conta nao autorizada"}, status=400)
    negada = _caixa_negada(request, conta)
    if negada:
        return negada
    if not _EMAIL_DEST.match(destino):
        return JsonResponse({"ok": False, "erro":
            "Destinatario invalido: use aluno@empresa.test ou suporte@empresa.test"},
            status=400)
    if not assunto or len(assunto) > 120 or "\n" in assunto or "\r" in assunto:
        return JsonResponse({"ok": False, "erro": "Assunto invalido"}, status=400)
    if len(corpo) > 5000:
        return JsonResponse({"ok": False, "erro": "Mensagem acima de 5000 caracteres"},
                            status=400)
    return JsonResponse({"ok": True, **correio.enviar(conta, destino, assunto, corpo)})

from . import ssh as sshmod

from .models import EstadoSistema


def _original_hostname():
    e = EstadoSistema.objects.filter(chave="hostname_original").first()
    return e.valor if e else None


def _guardar_original(valor):
    EstadoSistema.objects.update_or_create(
        chave="hostname_original", defaults={"valor": valor})


def _limpar_original():
    EstadoSistema.objects.filter(chave="hostname_original").delete()



@requer_perfil("administrador", "operador", "leitor")
def pagina_ssh(request):
    return render(request, "painel/ssh.html",
                  {"perfil": perfil_do_usuario(request.user)})


@requer_perfil("administrador", "operador", "leitor")
def api_ssh_info(request):
    try:
        return JsonResponse({"ok": True, **sshmod.informacoes(),
                             "original": _original_hostname()})
    except sshmod.IdentidadeInvalida:
        return JsonResponse({"ok": False, "erro":
            "Identidade do servidor SSH nao confere. Conexao recusada."})
    except Exception:
        return JsonResponse({"ok": False, "erro": "Falha na conexao SSH"})


@requer_perfil("administrador")
@require_POST
@registrar_operacao("SSH: alterar hostname")
def api_ssh_alterar(request):
    novo = request.POST.get("nome", "").strip()
    if not sshmod.NOME_OK.match(novo):
        return JsonResponse({"ok": False, "erro":
            "Nome invalido: use letras minusculas, numeros e hifen (ate 32)"}, status=400)
    try:
        info = sshmod.informacoes()
        if not _original_hostname():
            _guardar_original(info["hostname"])
        r = sshmod.alterar_hostname(novo)
        return JsonResponse({"ok": r["ok"], **r,
                             "original": _original_hostname()})
    except sshmod.IdentidadeInvalida:
        return JsonResponse({"ok": False, "erro": "Identidade do servidor nao confere"})
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Falha ao alterar por SSH")
        return JsonResponse({"ok": False, "erro": "Falha ao executar a operacao por SSH"})


@requer_perfil("administrador")
@require_POST
@registrar_operacao("SSH: restaurar hostname")
def api_ssh_restaurar(request):
    original = _original_hostname()
    if not original:
        return JsonResponse({"ok": False, "erro": "Nao ha valor original registrado"},
                            status=400)
    try:
        r = sshmod.alterar_hostname(original)
        if r["ok"]:
            _limpar_original()
        return JsonResponse({"ok": r["ok"], **r})
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Falha ao restaurar por SSH")
        return JsonResponse({"ok": False, "erro": "Falha ao restaurar por SSH"})


@requer_perfil("administrador", "operador", "leitor")
def pagina_logs(request):
    return render(request, "painel/logs.html",
                  {"perfil": perfil_do_usuario(request.user),
                   "servicos": sshmod.SERVICOS_LOG})


@requer_perfil("administrador", "operador", "leitor")
@registrar_operacao("Logs: consulta")
def api_logs(request):
    servico = request.GET.get("servico", "")
    linhas = request.GET.get("linhas", "50")
    filtro = request.GET.get("filtro", "").strip()[:60]
    if servico not in sshmod.SERVICOS_LOG or not linhas.isdigit() \
            or not 1 <= int(linhas) <= 200:
        return JsonResponse({"ok": False, "erro": "Parametros invalidos"}, status=400)
    try:
        r = sshmod.consultar_logs(servico, linhas)
        if r["codigo"] != 0:
            return JsonResponse({"ok": False, "erro": "O servidor recusou a consulta"})
        linhas_log = r["saida"].splitlines()
        if filtro:
            linhas_log = [l for l in linhas_log if filtro.lower() in l.lower()]
        return JsonResponse({"ok": True, "servico": servico, "linhas": linhas_log})
    except sshmod.IdentidadeInvalida:
        return JsonResponse({"ok": False, "erro": "Identidade do servidor nao confere"})
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Falha ao consultar logs")
        return JsonResponse({"ok": False, "erro": "Falha ao consultar os logs"})


@requer_perfil("administrador", "operador", "leitor")
def api_operacoes(request):
    perfil = perfil_do_usuario(request.user)
    usuario = None if perfil == "administrador" else request.user.username
    return JsonResponse({"ok": True, "operacoes": _listar_ops(usuario)})


from django.core.paginator import Paginator
from django.db.models import Q
from .models import Evento


@requer_perfil("administrador", "operador")
def pagina_auditoria(request):
    perfil = perfil_do_usuario(request.user)
    qs = Evento.objects.all()
    if perfil != "administrador":
        qs = qs.filter(usuario=request.user.username)
    resultado = request.GET.get("resultado", "")
    if resultado in ("ok", "falha", "negado"):
        qs = qs.filter(resultado=resultado)
    q = request.GET.get("q", "").strip()[:50]
    if q:
        qs = qs.filter(Q(acao__icontains=q) | Q(recurso__icontains=q)
                       | Q(usuario__icontains=q))
    pag = Paginator(qs, 20).get_page(request.GET.get("pagina"))
    return render(request, "painel/auditoria.html", {
        "perfil": perfil, "pag": pag, "resultado": resultado, "q": q,
        "escopo": "global" if perfil == "administrador" else "suas ações"})


from . import tarefas as tarefasmod
from .models import Tarefa


@requer_perfil("administrador", "operador", "leitor")
def pagina_servicos(request):
    perfil = perfil_do_usuario(request.user)
    return render(request, "painel/servicos.html",
                  {"perfil": perfil, "pode": perfil in ("administrador", "operador")})


@requer_perfil("administrador", "operador")
@require_POST
def api_servico_acao(request):
    servico = request.POST.get("servico", "")
    acao = request.POST.get("acao", "")
    try:
        t = tarefasmod.solicitar(request.user.username,
                                 perfil_do_usuario(request.user),
                                 servico, acao, request.correlacao)
    except ValueError:
        return JsonResponse({"ok": False, "erro": "Servico ou acao nao permitidos"},
                            status=400)
    except tarefasmod.Ocupado:
        return JsonResponse({"ok": False, "erro":
            "Ja existe uma operacao em andamento neste servico"}, status=409)
    return JsonResponse({"ok": True, "tarefa": str(t.id), "estado": t.estado},
                        status=202)


@requer_perfil("administrador", "operador")
def api_tarefa(request, tid):
    tarefasmod.expirar_pendentes()
    t = Tarefa.objects.filter(pk=tid).first()
    if not t or (perfil_do_usuario(request.user) != "administrador"
                 and t.usuario != request.user.username):
        return JsonResponse({"ok": False, "erro": "Tarefa nao encontrada"}, status=404)
    return JsonResponse({"ok": True, "tarefa": str(t.id), "estado": t.estado,
                         "servico": t.servico, "acao": t.acao, "detalhe": t.detalhe})


import re as _re3
import threading as _th
from .models import ConfigVersao

_LOCK_CFG = _th.Lock()


@requer_perfil("administrador", "operador", "leitor")
def pagina_config(request):
    perfil = perfil_do_usuario(request.user)
    return render(request, "painel/config.html",
                  {"perfil": perfil, "pode": perfil == "administrador"})


@requer_perfil("administrador", "operador", "leitor")
def api_config_info(request):
    try:
        estados = sshmod.configuracao_estado()
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Falha ao ler configuracoes")
        return JsonResponse({"ok": False, "erro": "Falha ao consultar o servidor"})
    itens = []
    for srv, (param, mn, mx, rotulo) in sshmod.CONFIG.items():
        hist = ConfigVersao.objects.filter(servico=srv, restaurada=False)[:5]
        itens.append({
            "servico": srv, "parametro": param, "rotulo": rotulo,
            "min": mn, "max": mx, "atual": estados.get(srv),
            "historico": [{"versao": h.versao, "de": h.valor_anterior,
                           "para": h.valor_novo, "usuario": h.usuario,
                           "instante": _tz_local(h.instante).strftime("%d/%m %H:%M:%S")}
                          for h in hist]})
    return JsonResponse({"ok": True, "itens": itens})


def _evento_config(request, servico, resultado, detalhe):
    Evento.objects.create(
        usuario=request.user.username, perfil=perfil_do_usuario(request.user),
        recurso=f"config/{servico}", acao="configuracao", resultado=resultado,
        correlacao=request.correlacao, ip=request.META.get("REMOTE_ADDR"),
        detalhe=detalhe[:200])


@requer_perfil("administrador")
@require_POST
@registrar_operacao("Configuração: aplicar")
def api_config_aplicar(request):
    servico = request.POST.get("servico", "")
    valor = request.POST.get("valor", "").strip()
    if servico not in sshmod.CONFIG or not _re3.fullmatch(r"\d{1,8}", valor):
        return JsonResponse({"ok": False, "erro": "Parametros invalidos"}, status=400)
    param, mn, mx, _ = sshmod.CONFIG[servico]
    if not mn <= int(valor) <= mx:
        return JsonResponse({"ok": False, "erro":
            f"Valor fora da faixa permitida ({mn} a {mx})"}, status=400)
    if not _LOCK_CFG.acquire(blocking=False):
        return JsonResponse({"ok": False, "erro":
            "Outra alteracao de configuracao esta em andamento"}, status=409)
    try:
        if Tarefa.objects.filter(servico=servico, estado__in=("solicitada", "em_execucao")).exists():
            return JsonResponse({"ok": False, "erro":
                "Ha uma operacao em andamento neste servico"}, status=409)
        antes = sshmod.configuracao("show", servico)["saida"]
        r = sshmod.configuracao("apply", servico, valor)
        if r["codigo"] == 3:
            motivo = r.get("erro") if servico == "ssh" and r.get("confirmado") is False else None
            _evento_config(request, servico, "falha",
                           f"{param}: {antes} -> {valor} " + ("sem confirmacao de nova conexao" if motivo else "recusada na validacao"))
            return JsonResponse({"ok": False, "erro": motivo or
                "Validacao falhou: a versao valida anterior foi preservada"})
        if r["codigo"] != 0:
            _evento_config(request, servico, "falha", f"{param}: {antes} -> {valor} erro do servidor")
            return JsonResponse({"ok": False, "erro": "O servidor recusou a alteracao"})
        m = _re3.search(r"versao=(\d{14})", r["saida"])
        depois = sshmod.configuracao("show", servico)["saida"]
        if not m or int(depois) != int(valor):
            _evento_config(request, servico, "falha", f"{param}: valor nao confirmado")
            return JsonResponse({"ok": False, "erro": "Alteracao nao confirmada apos a aplicacao"})
        ConfigVersao.objects.create(servico=servico, parametro=param, valor_anterior=antes,
                                    valor_novo=depois, versao=m.group(1),
                                    usuario=request.user.username)
        _evento_config(request, servico, "ok", f"{param}: {antes} -> {depois}")
        return JsonResponse({"ok": True, "anterior": antes, "atual": depois, "versao": m.group(1)})
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Falha ao aplicar configuracao")
        return JsonResponse({"ok": False, "erro": "Falha ao aplicar a configuracao"})
    finally:
        _LOCK_CFG.release()


@requer_perfil("administrador")
@require_POST
@registrar_operacao("Configuração: restaurar")
def api_config_restaurar(request):
    servico = request.POST.get("servico", "")
    versao = request.POST.get("versao", "")
    h = ConfigVersao.objects.filter(servico=servico, versao=versao, restaurada=False).first()
    if not h:
        return JsonResponse({"ok": False, "erro": "Versao nao encontrada"}, status=404)
    if not _LOCK_CFG.acquire(blocking=False):
        return JsonResponse({"ok": False, "erro":
            "Outra alteracao de configuracao esta em andamento"}, status=409)
    try:
        antes = sshmod.configuracao("show", servico)["saida"]
        r = sshmod.configuracao("restore", servico, versao)
        if r["codigo"] != 0:
            _evento_config(request, servico, "falha", f"restauracao da versao {versao} falhou")
            return JsonResponse({"ok": False, "erro": "A restauracao falhou; estado anterior mantido"})
        depois = sshmod.configuracao("show", servico)["saida"]
        if int(depois) != int(h.valor_anterior):
            _evento_config(request, servico, "falha", "restauracao nao confirmada")
            return JsonResponse({"ok": False, "erro": "Restauracao nao confirmada"})
        h.restaurada = True
        h.save()
        _evento_config(request, servico, "ok", f"{h.parametro}: {antes} -> {depois} (restauracao)")
        return JsonResponse({"ok": True, "anterior": antes, "atual": depois})
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Falha ao restaurar configuracao")
        return JsonResponse({"ok": False, "erro": "Falha ao restaurar a configuracao"})
    finally:
        _LOCK_CFG.release()
import re as _redns
import threading as _thdns
from .models import DnsVersao

_LOCK_DNS = _thdns.Lock()


@requer_perfil("administrador", "operador", "leitor")
def pagina_dns(request):
    perfil = perfil_do_usuario(request.user)
    return render(request, "painel/dns.html", {
        "perfil": perfil,
        "pode": perfil in ("administrador", "operador"),
    })


@requer_perfil("administrador", "operador", "leitor")
def api_dns_info(request):
    try:
        registros = sshmod.dns_listar()
        estado = coleta.estado_servico("named")
        saude = "responde" if coleta.porta_aberta(53) else "sem resposta"
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Falha ao consultar DNS")
        return JsonResponse({"ok": False, "erro": "Falha ao consultar servidor DNS"})

    hist = DnsVersao.objects.filter(restaurada=False)[:8]
    return JsonResponse({
        "ok": True,
        "zona": "empresa.test",
        "reversa": "100.168.192.in-addr.arpa",
        "porta": 53,
        "estado": estado,
        "saude": saude,
        "registros": registros,
        "historico": [
            {"versao": h.versao, "acao": h.acao, "descricao": h.descricao,
             "usuario": h.usuario, "instante": _tz_local(h.instante).strftime("%d/%m %H:%M:%S")}
            for h in hist
        ],
    })


def _evento_dns(request, acao, resultado, detalhe):
    Evento.objects.create(
        usuario=request.user.username,
        perfil=perfil_do_usuario(request.user),
        recurso="dns/empresa.test",
        acao=f"dns {acao}",
        resultado=resultado,
        correlacao=request.correlacao,
        ip=request.META.get("REMOTE_ADDR"),
        detalhe=detalhe[:200],
    )


@requer_perfil("administrador", "operador")
@require_POST
@registrar_operacao("DNS: alterar zona")
def api_dns_operar(request):
    op = request.POST.get("op", "").strip()
    nome = request.POST.get("nome", "").strip().lower()
    tipo = request.POST.get("tipo", "").strip().upper()
    valor = request.POST.get("valor", "").strip().lower()
    antigo = request.POST.get("antigo", "").strip().lower()

    if op == "add":
        args = ["add", nome, tipo, valor]
        desc = f"+ {nome} {tipo} {valor}"
    elif op == "edit":
        args = ["edit", nome, tipo, antigo, valor]
        desc = f"~ {nome} {tipo}: {antigo} -> {valor}"
    elif op == "del":
        args = ["del", nome, tipo, valor]
        desc = f"- {nome} {tipo} {valor}"
    else:
        return JsonResponse({"ok": False, "erro": "Operacao invalida"}, status=400)

    if not _LOCK_DNS.acquire(blocking=False):
        return JsonResponse({"ok": False, "erro": "Outra alteracao DNS esta em andamento"}, status=409)
    try:
        r = sshmod.dns_executar(args)
        if r["codigo"] != 0:
            _evento_dns(request, op, "falha", f"{desc} ({r['erro']})")
            return JsonResponse({"ok": False, "erro": r["erro"] or "Falha ao atualizar zona"}, status=400)
        m = _redns.search(r"versao=(\d{14})", r["saida"])
        if m:
            DnsVersao.objects.create(acao=op, descricao=desc[:150], versao=m.group(1), usuario=request.user.username)
        _evento_dns(request, op, "ok", desc)
        return JsonResponse({"ok": True})
    finally:
        _LOCK_DNS.release()


@requer_perfil("administrador", "operador")
@require_POST
@registrar_operacao("DNS: restaurar zona")
def api_dns_restaurar(request):
    versao = request.POST.get("versao", "").strip()
    h = DnsVersao.objects.filter(versao=versao, restaurada=False).first()
    if not h:
        return JsonResponse({"ok": False, "erro": "Versao nao encontrada"}, status=404)
    if not _LOCK_DNS.acquire(blocking=False):
        return JsonResponse({"ok": False, "erro": "Outra alteracao DNS esta em andamento"}, status=409)
    try:
        r = sshmod.dns_executar(["restore", versao])
        if r["codigo"] != 0:
            _evento_dns(request, "restore", "falha", f"versao {versao}: {r['erro']}")
            return JsonResponse({"ok": False, "erro": r["erro"] or "Falha ao restaurar"}, status=400)
        h.restaurada = True
        h.save()
        _evento_dns(request, "restore", "ok", f"restaurada versao {versao} ({h.descricao})")
        return JsonResponse({"ok": True})
    finally:
        _LOCK_DNS.release()


import json as _json_dhcp
import re as _re_dhcp
import threading as _th_dhcp
import time as _time_dhcp
from datetime import datetime as _dt_dhcp

_LOCK_DHCP = _th_dhcp.Lock()
_MAC_RE = _re_dhcp.compile(r"^([0-9a-f]{2}:){5}[0-9a-f]{2}$")
_IP_RE = _re_dhcp.compile(r"^192\.168\.100\.\d{1,3}$")
_HOST_RE = _re_dhcp.compile(r"^[a-z0-9]([a-z0-9-]{0,30}[a-z0-9])?$")


@requer_perfil("administrador", "operador", "leitor")
def pagina_dhcp(request):
    perfil = perfil_do_usuario(request.user)
    return render(request, "painel/dhcp.html",
                  {"perfil": perfil, "pode": perfil == "administrador"})


@requer_perfil("administrador", "operador", "leitor")
def api_dhcp_info(request):
    try:
        d = sshmod.dhcp_info()
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Falha ao consultar DHCP")
        return JsonResponse({"ok": False, "erro": "Falha ao consultar o servidor"})
    agora = _time_dhcp.time()
    reservados = {r.get("hw-address", "").lower(): r.get("ip-address")
                  for r in (d["reservas"] or [])}
    concessoes = []
    for c in (d["leases"] or []):
        ativa = c["expira"] > agora and c["estado"] == "0"
        concessoes.append({**c, "situacao": "ativa" if ativa else "expirada",
                           "expira_txt": _dt_dhcp.fromtimestamp(c["expira"]).strftime("%d/%m %H:%M:%S"),
                           "reservada": reservados.get(c["mac"].lower()) == c["ip"]})
    return JsonResponse({"ok": True, "concessoes": concessoes, "reservas": d["reservas"] or [],
                         "config": d["config"], "versoes": d["versoes"] or []})


def _evento_dhcp(request, resultado, detalhe):
    Evento.objects.create(
        usuario=request.user.username, perfil=perfil_do_usuario(request.user),
        recurso="dhcp/reservas", acao="dhcp", resultado=resultado,
        correlacao=request.correlacao, ip=request.META.get("REMOTE_ADDR"), detalhe=detalhe[:200])


def _executar_dhcp(request, acao, args, descricao):
    if not _LOCK_DHCP.acquire(blocking=False):
        return JsonResponse({"ok": False, "erro": "Outra alteracao de DHCP esta em andamento"}, status=409)
    try:
        codigo, saida, erro = sshmod.dhcp(acao, *args)
        if codigo == 0:
            versao = _json_dhcp.loads(saida).get("versao", "")
            _evento_dhcp(request, "ok", f"{descricao} (versao anterior {versao})")
            return JsonResponse({"ok": True, "mensagem": descricao, "versao": versao})
        _evento_dhcp(request, "falha", f"{descricao}: {erro}")
        status = 400 if codigo == 2 else 200
        return JsonResponse({"ok": False, "erro": erro or "O servidor recusou a alteracao"}, status=status)
    except ValueError:
        return JsonResponse({"ok": False, "erro": "Parametros invalidos"}, status=400)
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Falha na operacao DHCP")
        return JsonResponse({"ok": False, "erro": "Falha ao executar a operacao"})
    finally:
        _LOCK_DHCP.release()


@requer_perfil("administrador")
@require_POST
@registrar_operacao("DHCP: reserva")
def api_dhcp_reserva(request):
    acao = request.POST.get("acao", "")
    mac = request.POST.get("mac", "").strip().lower().replace("-", ":")
    ip = request.POST.get("ip", "").strip()
    host = request.POST.get("hostname", "").strip().lower()
    if acao not in ("add", "alter", "del") or not _MAC_RE.match(mac):
        return JsonResponse({"ok": False, "erro": "MAC invalido (formato aa:bb:cc:dd:ee:ff)"}, status=400)
    if acao in ("add", "alter") and not _IP_RE.match(ip):
        return JsonResponse({"ok": False, "erro": "IP invalido: use 192.168.100.x"}, status=400)
    if host and not _HOST_RE.match(host):
        return JsonResponse({"ok": False, "erro": "Nome de host invalido"}, status=400)
    args = {"add": [mac, ip] + ([host] if host else []), "alter": [mac, ip], "del": [mac]}[acao]
    texto = {"add": f"criar reserva {mac} -> {ip}", "alter": f"alterar reserva {mac} -> {ip}",
             "del": f"remover reserva {mac}"}[acao]
    return _executar_dhcp(request, acao, args, texto)


@requer_perfil("administrador")
@require_POST
@registrar_operacao("DHCP: restaurar")
def api_dhcp_restaurar(request):
    versao = request.POST.get("versao", "")
    if not _re_dhcp.fullmatch(r"\d{14}", versao):
        return JsonResponse({"ok": False, "erro": "Versao invalida"}, status=400)
    return _executar_dhcp(request, "restore", [versao], f"restaurar configuracao {versao}")


import hashlib as _hash_repo
import json as _json_repo
import re as _re_repo
import threading as _th_repo

_LOCK_REPO = _th_repo.Lock()
_DEB_NOME = _re_repo.compile(r"^[A-Za-z0-9][A-Za-z0-9+._~-]{0,120}\.deb$")
_PKG_NOME = _re_repo.compile(r"^[a-z0-9][a-z0-9+.-]{1,60}$")


def _evento_repo(request, resultado, detalhe):
    Evento.objects.create(
        usuario=request.user.username, perfil=perfil_do_usuario(request.user),
        recurso="repositorio/empresa", acao="repositorio", resultado=resultado,
        correlacao=request.correlacao, ip=request.META.get("REMOTE_ADDR"), detalhe=detalhe[:200])


@requer_perfil("administrador", "operador", "leitor")
def pagina_repo(request):
    perfil = perfil_do_usuario(request.user)
    return render(request, "painel/repo.html", {
        "perfil": perfil, "pode_publicar": perfil in ("administrador", "operador"),
        "pode_remover": perfil == "administrador"})


@requer_perfil("administrador", "operador", "leitor")
def api_repo_info(request):
    try:
        codigo, saida, _ = sshmod.repo("estado")
        if codigo != 0:
            return JsonResponse({"ok": False, "erro": "O servidor recusou a consulta"})
        return JsonResponse({"ok": True, **_json_repo.loads(saida)})
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Falha ao consultar repositorio")
        return JsonResponse({"ok": False, "erro": "Falha ao consultar o servidor"})


@requer_perfil("administrador", "operador", "leitor")
@registrar_operacao("Repositório: verificar")
def api_repo_verificar(request):
    try:
        codigo, saida, _ = sshmod.repo("verificar")
        d = _json_repo.loads(saida)
        ok = d["assinatura_ok"] and d["indice_ok"] and d["pool_ok"]
        _evento_repo(request, "ok" if ok else "falha",
                     "verificacao: " + ("integro" if ok else "INTEGRIDADE COMPROMETIDA"))
        return JsonResponse({"ok": True, "integro": ok, **d})
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Falha ao verificar repositorio")
        return JsonResponse({"ok": False, "erro": "Falha ao verificar o repositorio"})


@requer_perfil("administrador", "operador")
@require_POST
@registrar_operacao("Repositório: publicar")
def api_repo_publicar(request):
    arq = request.FILES.get("pacote")
    if not arq:
        return JsonResponse({"ok": False, "erro": "Selecione um arquivo .deb"}, status=400)
    if not _DEB_NOME.match(arq.name):
        return JsonResponse({"ok": False, "erro": "Nome invalido: use um arquivo .deb sem espacos"}, status=400)
    if arq.size > 5 * 1024 * 1024:
        return JsonResponse({"ok": False, "erro": "Pacote acima de 5 MB"}, status=400)
    dados = arq.read()
    if not dados.startswith(b"!<arch>\n") or b"debian-binary" not in dados[:100]:
        return JsonResponse({"ok": False, "erro": "O arquivo nao e um pacote .deb"}, status=400)
    sha_local = _hash_repo.sha256(dados).hexdigest()
    if not _LOCK_REPO.acquire(blocking=False):
        return JsonResponse({"ok": False, "erro": "Outra operacao no repositorio esta em andamento"}, status=409)
    try:
        codigo, saida, erro = sshmod.repo_publicar(dados)
        if codigo != 0:
            _evento_repo(request, "falha", f"publicar {arq.name}: {erro}")
            return JsonResponse({"ok": False, "erro": erro or "O servidor recusou o pacote"},
                                status=400 if codigo == 2 else 200)
        d = _json_repo.loads(saida)
        integro = d["sha256"] == sha_local
        _evento_repo(request, "ok" if integro else "falha",
                     f"publicado {d['pacote']} {d['versao']} sha256 {d['sha256'][:16]}")
        return JsonResponse({"ok": integro, **d, "sha256_enviado": sha_local,
                             "erro": None if integro else "Hash diferente apos a transferencia"})
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Falha ao publicar pacote")
        return JsonResponse({"ok": False, "erro": "Falha ao publicar o pacote"})
    finally:
        _LOCK_REPO.release()


@requer_perfil("administrador")
@require_POST
@registrar_operacao("Repositório: remover")
def api_repo_remover(request):
    pkg = request.POST.get("pacote", "")
    if not _PKG_NOME.match(pkg):
        return JsonResponse({"ok": False, "erro": "Nome de pacote invalido"}, status=400)
    if not _LOCK_REPO.acquire(blocking=False):
        return JsonResponse({"ok": False, "erro": "Outra operacao no repositorio esta em andamento"}, status=409)
    try:
        codigo, saida, erro = sshmod.repo("remover", pkg)
        _evento_repo(request, "ok" if codigo == 0 else "falha", f"remover {pkg}" + (f": {erro}" if erro else ""))
        if codigo != 0:
            return JsonResponse({"ok": False, "erro": erro or "Falha ao remover"}, status=400 if codigo == 2 else 200)
        return JsonResponse({"ok": True, "removido": pkg})
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Falha ao remover pacote")
        return JsonResponse({"ok": False, "erro": "Falha ao remover o pacote"})
    finally:
        _LOCK_REPO.release()


import hashlib as _hash_repo
import json as _json_repo
import re as _re_repo
import threading as _th_repo

_LOCK_REPO = _th_repo.Lock()
_DEB_NOME = _re_repo.compile(r"^[A-Za-z0-9][A-Za-z0-9+._~-]{0,120}\.deb$")
_PKG_NOME = _re_repo.compile(r"^[a-z0-9][a-z0-9+.-]{1,60}$")


def _evento_repo(request, resultado, detalhe):
    Evento.objects.create(
        usuario=request.user.username, perfil=perfil_do_usuario(request.user),
        recurso="repositorio/empresa", acao="repositorio", resultado=resultado,
        correlacao=request.correlacao, ip=request.META.get("REMOTE_ADDR"), detalhe=detalhe[:200])


@requer_perfil("administrador", "operador", "leitor")
def pagina_repo(request):
    perfil = perfil_do_usuario(request.user)
    return render(request, "painel/repo.html", {
        "perfil": perfil, "pode_publicar": perfil in ("administrador", "operador"),
        "pode_remover": perfil == "administrador"})


@requer_perfil("administrador", "operador", "leitor")
def api_repo_info(request):
    try:
        codigo, saida, _ = sshmod.repo("estado")
        if codigo != 0:
            return JsonResponse({"ok": False, "erro": "O servidor recusou a consulta"})
        return JsonResponse({"ok": True, **_json_repo.loads(saida)})
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Falha ao consultar repositorio")
        return JsonResponse({"ok": False, "erro": "Falha ao consultar o servidor"})


@requer_perfil("administrador", "operador", "leitor")
@registrar_operacao("Repositório: verificar")
def api_repo_verificar(request):
    try:
        codigo, saida, _ = sshmod.repo("verificar")
        d = _json_repo.loads(saida)
        ok = d["assinatura_ok"] and d["indice_ok"] and d["pool_ok"]
        _evento_repo(request, "ok" if ok else "falha",
                     "verificacao: " + ("integro" if ok else "INTEGRIDADE COMPROMETIDA"))
        return JsonResponse({"ok": True, "integro": ok, **d})
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Falha ao verificar repositorio")
        return JsonResponse({"ok": False, "erro": "Falha ao verificar o repositorio"})


@requer_perfil("administrador", "operador")
@require_POST
@registrar_operacao("Repositório: publicar")
def api_repo_publicar(request):
    arq = request.FILES.get("pacote")
    if not arq:
        return JsonResponse({"ok": False, "erro": "Selecione um arquivo .deb"}, status=400)
    if not _DEB_NOME.match(arq.name):
        return JsonResponse({"ok": False, "erro": "Nome invalido: use um arquivo .deb sem espacos"}, status=400)
    if arq.size > 5 * 1024 * 1024:
        return JsonResponse({"ok": False, "erro": "Pacote acima de 5 MB"}, status=400)
    dados = arq.read()
    if not dados.startswith(b"!<arch>\n") or b"debian-binary" not in dados[:100]:
        return JsonResponse({"ok": False, "erro": "O arquivo nao e um pacote .deb"}, status=400)
    sha_local = _hash_repo.sha256(dados).hexdigest()
    if not _LOCK_REPO.acquire(blocking=False):
        return JsonResponse({"ok": False, "erro": "Outra operacao no repositorio esta em andamento"}, status=409)
    try:
        codigo, saida, erro = sshmod.repo_publicar(dados)
        if codigo != 0:
            _evento_repo(request, "falha", f"publicar {arq.name}: {erro}")
            return JsonResponse({"ok": False, "erro": erro or "O servidor recusou o pacote"},
                                status=400 if codigo == 2 else 200)
        d = _json_repo.loads(saida)
        integro = d["sha256"] == sha_local
        _evento_repo(request, "ok" if integro else "falha",
                     f"publicado {d['pacote']} {d['versao']} sha256 {d['sha256'][:16]}")
        return JsonResponse({"ok": integro, **d, "sha256_enviado": sha_local,
                             "erro": None if integro else "Hash diferente apos a transferencia"})
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Falha ao publicar pacote")
        return JsonResponse({"ok": False, "erro": "Falha ao publicar o pacote"})
    finally:
        _LOCK_REPO.release()


@requer_perfil("administrador")
@require_POST
@registrar_operacao("Repositório: remover")
def api_repo_remover(request):
    pkg = request.POST.get("pacote", "")
    if not _PKG_NOME.match(pkg):
        return JsonResponse({"ok": False, "erro": "Nome de pacote invalido"}, status=400)
    if not _LOCK_REPO.acquire(blocking=False):
        return JsonResponse({"ok": False, "erro": "Outra operacao no repositorio esta em andamento"}, status=409)
    try:
        codigo, saida, erro = sshmod.repo("remover", pkg)
        _evento_repo(request, "ok" if codigo == 0 else "falha", f"remover {pkg}" + (f": {erro}" if erro else ""))
        if codigo != 0:
            return JsonResponse({"ok": False, "erro": erro or "Falha ao remover"}, status=400 if codigo == 2 else 200)
        return JsonResponse({"ok": True, "removido": pkg})
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Falha ao remover pacote")
        return JsonResponse({"ok": False, "erro": "Falha ao remover o pacote"})
    finally:
        _LOCK_REPO.release()
