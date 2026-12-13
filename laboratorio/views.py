from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_POST

from painel.permissoes import perfil_do_usuario, requer_perfil
from painel import auditoria

from . import servico
from .models import Capacidade, Imagem, Instancia, Perfil
from .servico import Recusa

ROTULOS = {"solicitada": "Solicitada", "em_criacao": "Em criação", "iniciando": "Iniciando",
           "disponivel": "Disponível", "desligando": "Desligando", "desligada": "Desligada",
           "falha": "Falha", "em_exclusao": "Em exclusão", "excluida": "Excluída"}


def _hora(dt):
    return timezone.localtime(dt).strftime("%d/%m %H:%M:%S") if dt else None


def _instancia_json(i, usuario, perfil):
    dono = i.proprietario_id == usuario.id
    return {
        "id": str(i.id), "nome": i.nome, "proprietario": i.proprietario.username, "minha": dono,
        "imagem": f"{i.imagem.nome} {i.imagem.versao}", "perfil": i.perfil.nome,
        "cpus": i.cpus, "memoria_mb": i.memoria_mb, "estado": i.estado, "rotulo": ROTULOS[i.estado],
        "detalhe": i.detalhe, "mac": i.mac, "ip": i.ip if (dono or perfil == "administrador") else None,
        "hostname": i.hostname, "vbox_uuid": i.vbox_uuid, "criada": _hora(i.criada),
        "pronta_em": _hora(i.pronta_em), "segundos_ate_pronta": i.segundos_ate_pronta,
        "medido": i.medido, "limpeza_pendente": i.limpeza_pendente,
        "transicoes": [{"de": t.de, "para": t.para, "instante": _hora(t.instante), "usuario": t.usuario,
                        "detalhe": t.detalhe} for t in i.transicoes.all()[:8]],
        "pode_operar": perfil in ("administrador", "operador") and (dono or perfil == "administrador"),
        "pode_acessar": dono and perfil in ("administrador", "operador"),
    }


def _obter(request, iid, so_dono=False):
    """Autorizacao por recurso: proprietario (ou administrador, exceto para acesso ao desktop)."""
    perfil = perfil_do_usuario(request.user)
    inst = Instancia.objects.select_related("proprietario").filter(pk=iid).first()
    dono = inst is not None and inst.proprietario_id == request.user.id
    if inst is None or not (dono or (perfil == "administrador" and not so_dono)):
        auditoria.registrar(request, perfil, "negado", "instancia de outro usuario ou inexistente")
        raise Recusa(404, "nao_encontrada", "Instância não encontrada")
    return inst


def _resp_recusa(e):
    return JsonResponse({"ok": False, "erro": e.mensagem, "codigo": e.codigo}, status=e.status)


@requer_perfil("administrador", "operador", "leitor")
def pagina(request):
    perfil = perfil_do_usuario(request.user)
    return render(request, "laboratorio/laboratorio.html", {
        "perfil": perfil, "pode": perfil in ("administrador", "operador")})


@requer_perfil("administrador", "operador", "leitor")
def api_info(request):
    servico.acordar()
    perfil = perfil_do_usuario(request.user)
    cap = Capacidade.atual()
    inv = servico.inventario()
    host = (inv["dados"] or {}).get("host")
    qs = Instancia.objects.select_related("proprietario", "imagem", "perfil").exclude(estado="excluida")
    if perfil != "administrador":
        qs = qs.filter(proprietario=request.user)
    cota = servico._cota(request.user)
    minhas = Instancia.objects.filter(proprietario=request.user, estado__in=Instancia.EXISTENTES)
    return JsonResponse({
        "ok": True, "perfil": perfil,
        "imagens": [{"codigo": m.codigo, "nome": m.nome, "versao": m.versao, "sistema": m.sistema,
                     "aplicacoes": m.aplicacoes, "sha256": m.sha256_disco[:16]}
                    for m in Imagem.objects.filter(ativa=True)],
        "perfis": [{"codigo": p.codigo, "nome": p.nome, "cpus": p.cpus, "memoria_mb": p.memoria_mb}
                   for p in Perfil.objects.filter(ativo=True)],
        "cota": {"max_instancias": cota.max_instancias, "max_memoria_mb": cota.max_memoria_mb,
                 "usadas": minhas.count()},
        "capacidade": {"max_ativas": cap.max_ativas, "cpus": cap.cpus_reservaveis,
                       "memoria_mb": cap.memoria_reservavel_mb, "reservado": servico.reservado()},
        "host": host, "host_idade_s": inv["idade_s"], "host_desatualizado": inv["desatualizado"],
        "agente_erro": inv["erro"], "virtualbox": (inv["dados"] or {}).get("virtualbox"),
        "instancias": [_instancia_json(i, request.user, perfil) for i in qs[:20]],
    })


@requer_perfil("administrador", "operador")
@require_POST
def api_solicitar(request):
    try:
        inst, nova = servico.solicitar(request.user, perfil_do_usuario(request.user),
                                       request.POST.get("imagem", ""), request.POST.get("perfil", ""),
                                       request.POST.get("op_id", ""), request.correlacao)
    except Recusa as e:
        return _resp_recusa(e)
    return JsonResponse({"ok": True, "id": str(inst.id), "nome": inst.nome, "repetida": not nova,
                         "estado": inst.estado}, status=202 if nova else 200)


@requer_perfil("administrador", "operador")
@require_POST
def api_acao(request, iid, acao):
    try:
        inst = _obter(request, iid, so_dono=(acao == "acesso"))
        if acao == "iniciar":
            servico.iniciar(inst, request.user)
        elif acao == "desligar":
            servico.desligar(inst, request.user)
        elif acao == "excluir":
            servico.excluir(inst, request.user)
        elif acao == "acesso":
            dados = servico.gerar_acesso(inst, request.user)
            servico._evento(inst, request.user.username, perfil_do_usuario(request.user),
                            "gerar acesso ao desktop", "ok", "senha nova gerada (nao registrada)")
            return JsonResponse({"ok": True, **dados})
        else:
            return JsonResponse({"ok": False, "erro": "Ação inválida"}, status=400)
    except Recusa as e:
        return _resp_recusa(e)
    return JsonResponse({"ok": True, "estado": Instancia.objects.get(pk=inst.pk).estado}, status=202)
