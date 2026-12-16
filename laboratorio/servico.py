"""Provisionador do laboratorio virtual: admissao, fila, maquina de estados e reconciliacao.

Fluxo: solicitada -> em_criacao -> iniciando -> disponivel -> desligando -> desligada
       (qualquer passo) -> falha ; desligada/disponivel/falha -> em_exclusao -> excluida
Cada passo consulta o host antes de agir (reconciliacao), entao um reinicio do backend
ou do agente retoma do ultimo estado gravado sem clonar em duplicidade.
"""
import logging
import re
import secrets
import threading
import time
import uuid
from datetime import timedelta

from django.db import close_old_connections, transaction
from django.db.models import Count, F, Sum
from django.utils import timezone

from painel.models import Evento

from . import agente, convidado
from .models import Capacidade, Cota, Imagem, Instancia, Perfil, Transicao

log = logging.getLogger(__name__)
RE_OP = re.compile(r"^[0-9a-f]{32}$")
ESPERA_AGENTE = timedelta(minutes=10)    # agente fora do ar: aguarda e depois falha
ESPERA_PRONTIDAO = timedelta(minutes=6)  # ligada sem IP/RDP: falha
ESPERA_ACPI = timedelta(seconds=90)      # sem resposta ao ACPI: desligamento forcado


class Recusa(Exception):
    def __init__(self, status, codigo, mensagem):
        super().__init__(mensagem)
        self.status, self.codigo, self.mensagem = status, codigo, mensagem


# ------------------------------------------------------------------ apoio
def _evento(inst, usuario, perfil, acao, resultado, detalhe=""):
    Evento.objects.create(usuario=usuario[:150], perfil=perfil or "", recurso=f"laboratorio/{inst.nome}",
                          acao=acao[:100], resultado=resultado,
                          correlacao=inst.correlacao or uuid.uuid4().hex, detalhe=detalhe[:200])


def mudar(inst, para, detalhe="", usuario="sistema", **campos):
    de = inst.estado
    inst.estado, inst.detalhe = para, detalhe[:200]
    for k, v in campos.items():
        setattr(inst, k, v)
    inst.save()
    Transicao.objects.create(instancia=inst, de=de, para=para, usuario=usuario[:150], detalhe=detalhe[:200])
    if para in ("disponivel", "desligada", "falha", "excluida"):
        _evento(inst, usuario, "", f"instancia {para}", "falha" if para == "falha" else "ok", detalhe)


def _desde(inst):
    t = inst.transicoes.order_by("-id").first()
    return timezone.now() - (t.instante if t else inst.criada)


def _anotar(inst, detalhe):
    if inst.detalhe != detalhe[:200]:
        inst.detalhe = detalhe[:200]
        inst.save(update_fields=["detalhe", "atualizada"])


def _cota(user):
    c = Cota.objects.filter(usuario=user).first()
    return c or Cota(usuario=user)  # padrao: 1 instancia, 1024 MiB


def reservado(excluir=None):
    q = Instancia.objects.filter(estado__in=Instancia.RESERVAM)
    if excluir is not None:
        q = q.exclude(pk=excluir.pk)
    a = q.aggregate(n=Count("id"), cpus=Sum("cpus"), mem=Sum("memoria_mb"))
    return {"instancias": a["n"] or 0, "cpus": a["cpus"] or 0, "memoria_mb": a["mem"] or 0}


def _checar_capacidade(cap, cpus, mem, excluir=None):
    r = reservado(excluir)
    if r["instancias"] >= cap.max_ativas:
        raise Recusa(409, "sem_capacidade",
                     f"Capacidade esgotada: {r['instancias']} de {cap.max_ativas} instancia(s) ativa(s) no host")
    if r["cpus"] + cpus > cap.cpus_reservaveis or r["memoria_mb"] + mem > cap.memoria_reservavel_mb:
        raise Recusa(409, "sem_capacidade",
                     f"Sem recursos: reservado {r['cpus']}/{cap.cpus_reservaveis} vCPU e "
                     f"{r['memoria_mb']}/{cap.memoria_reservavel_mb} MiB; o perfil pede {cpus} vCPU/{mem} MiB")


def _travar():
    """Primeira escrita da transacao: no SQLite obtem a trava de escrita, serializando admissoes."""
    Capacidade.atual()
    Capacidade.objects.filter(pk=1).update(contador=F("contador") + 1)
    return Capacidade.objects.get(pk=1)


def _novo_mac():
    while True:
        mac = "080027" + secrets.token_hex(3).upper()
        if not Instancia.objects.filter(mac=mac).exists():
            return mac


# ------------------------------------------------------------------ operacoes do usuario
def solicitar(user, perfil_console, imagem_cod, perfil_cod, op_id, correlacao):
    if not RE_OP.match(op_id or ""):
        raise Recusa(400, "op_invalida", "Identificador da solicitacao invalido")
    imagem = Imagem.objects.filter(codigo=imagem_cod, ativa=True).first()
    perfil = Perfil.objects.filter(codigo=perfil_cod, ativo=True).first()
    if not imagem or not perfil:
        raise Recusa(400, "catalogo", "Imagem ou perfil inexistente ou inativo")
    with transaction.atomic():
        cap = _travar()
        existente = Instancia.objects.filter(op_id=op_id).first()
        if existente:                       # repeticao: devolve a mesma instancia
            if existente.proprietario_id != user.id:
                raise Recusa(409, "op_em_uso", "Identificador ja usado")
            return existente, False
        cota = _cota(user)
        minhas = Instancia.objects.filter(proprietario=user, estado__in=Instancia.EXISTENTES)
        if minhas.count() >= cota.max_instancias:
            raise Recusa(409, "cota_excedida",
                         f"Cota excedida: {minhas.count()} de {cota.max_instancias} instancia(s). "
                         "Exclua uma instancia antes de pedir outra.")
        mem_minha = minhas.filter(estado__in=Instancia.RESERVAM).aggregate(m=Sum("memoria_mb"))["m"] or 0
        if mem_minha + perfil.memoria_mb > cota.max_memoria_mb:
            raise Recusa(409, "cota_excedida",
                         f"Cota de memoria excedida: {mem_minha}+{perfil.memoria_mb} > {cota.max_memoria_mb} MiB")
        if Instancia.objects.filter(estado__in=Instancia.EXISTENTES).count() >= cap.max_registradas:
            raise Recusa(409, "sem_capacidade", "Limite de instancias registradas (disco) no host atingido")
        _checar_capacidade(cap, perfil.cpus, perfil.memoria_mb)
        login = convidado.login_para(user.username)
        inst = Instancia.objects.create(
            nome=f"LAB-{login}-{secrets.token_hex(3)}", op_id=op_id, proprietario=user,
            imagem=imagem, perfil=perfil, cpus=perfil.cpus, memoria_mb=perfil.memoria_mb,
            mac=_novo_mac(), correlacao=correlacao, inicio_ciclo=timezone.now(),
            detalhe="Recursos reservados; aguardando o provisionador")
        Transicao.objects.create(instancia=inst, de="", para="solicitada", usuario=user.username,
                                 detalhe=f"{imagem} · {perfil}")
    _evento(inst, user.username, perfil_console, "solicitar instancia", "ok",
            f"{imagem.codigo}/{perfil.codigo} reservado")
    acordar()
    return inst, True


def iniciar(inst, user):
    with transaction.atomic():
        cap = _travar()
        inst.refresh_from_db()
        if inst.estado != "desligada":
            raise Recusa(409, "estado", f"So e possivel iniciar uma instancia desligada (atual: {inst.estado})")
        _checar_capacidade(cap, inst.cpus, inst.memoria_mb, excluir=inst)
        mudar(inst, "iniciando", "Recursos reservados; ligando", user.username, inicio_ciclo=timezone.now())
    acordar()


def desligar(inst, user):
    with transaction.atomic():
        inst = Instancia.objects.select_for_update().get(pk=inst.pk)
        if inst.estado not in ("disponivel", "iniciando"):
            raise Recusa(409, "estado", f"Instancia nao esta ligada (atual: {inst.estado})")
        mudar(inst, "desligando", "Desligamento solicitado", user.username)
    acordar()


def excluir(inst, user):
    with transaction.atomic():
        inst = Instancia.objects.select_for_update().get(pk=inst.pk)
        if inst.estado not in ("desligada", "disponivel", "falha"):
            raise Recusa(409, "estado", f"Nao e possivel excluir agora (atual: {inst.estado})")
        mudar(inst, "em_exclusao", "Exclusao solicitada (o disco da instancia sera apagado)", user.username)
    acordar()


def gerar_acesso(inst, user):
    """Gera uma senha nova para o desktop e a devolve uma unica vez (nao e gravada)."""
    inst.refresh_from_db()
    if inst.estado != "disponivel" or not inst.ip:
        raise Recusa(409, "estado", "O desktop ainda nao esta disponivel")
    senha = secrets.token_urlsafe(9)
    try:
        convidado.definir_usuario(inst.ip, inst.impressao_host, inst.usuario_desktop, senha)
    except Exception as e:
        log.warning("acesso %s: %s", inst.nome, e)
        raise Recusa(502, "convidado", "Nao foi possivel definir a senha no desktop")
    return {"ip": inst.ip, "porta": 3389, "usuario": inst.usuario_desktop, "senha": senha,
            "hostname": inst.hostname}


# ------------------------------------------------------------------ trabalhador
_acordar = threading.Event()
_thread = None
_thread_trava = threading.Lock()
_ultima_reconciliacao = 0.0


def acordar():
    global _thread
    with _thread_trava:
        if _thread is None or not _thread.is_alive():
            _thread = threading.Thread(target=_laco, name="lab-provisionador", daemon=True)
            _thread.start()
    _acordar.set()


def _laco():
    global _ultima_reconciliacao
    while True:
        espera = 10
        close_old_connections()
        try:
            espera = rodada()
            if time.monotonic() - _ultima_reconciliacao > 60:
                _ultima_reconciliacao = time.monotonic()
                reconciliar()
        except Exception:
            log.exception("erro no provisionador")
        finally:
            close_old_connections()
        if espera:
            _acordar.wait(espera)
            _acordar.clear()


def rodada():
    """Executa um passo da instancia pendente mais antiga. Retorna segundos de espera."""
    for inst in Instancia.objects.filter(limpeza_pendente=True)[:3]:
        _limpar(inst)
    inst = Instancia.objects.filter(estado__in=Instancia.PENDENTES).order_by("atualizada").first()
    if inst is None:
        return 10
    try:
        return _passo(inst)
    except agente.AgenteIndisponivel as e:
        if _desde(inst) > ESPERA_AGENTE:
            _falhar(inst, "Agente do host indisponivel por mais de 10 min", limpar=inst.estado != "solicitada")
            return 0
        _anotar(inst, f"Aguardando o agente do host ({e})")
        return 10
    except agente.ResultadoDesconhecido:
        if _desde(inst) > ESPERA_AGENTE:
            _falhar(inst, "Agente sem resposta por mais de 10 min", limpar=inst.estado != "solicitada")
            return 0
        _anotar(inst, "Resultado desconhecido (timeout); reconciliando com o host antes de repetir")
        return 5
    except convidado.ConvidadoErro as e:
        _falhar(inst, str(e), limpar=False)
        return 0


def _catalogo_pelo_convidado(inst, sistema):
    """O catalogo mostra o sistema que o desktop realmente roda (lido de /etc/os-release)."""
    m = re.search(r"(\d+\.\d+)", sistema or "")
    if not m:
        return
    img = inst.imagem
    novo_sistema = f"{sistema} · LXQt + xrdp"[:120]
    novo_nome = f"Lubuntu {m.group(1)}{' LTS' if 'LTS' in sistema else ''} Desktop"[:80]
    if (img.sistema, img.nome) == (novo_sistema, novo_nome):
        return
    antes = img.sistema
    img.sistema, img.nome = novo_sistema, novo_nome
    img.save(update_fields=["sistema", "nome"])
    _evento(inst, "sistema", "", "atualizar catalogo", "ok", f"{antes} -> {novo_sistema}"[:200])


def _falhar(inst, motivo, limpar):
    mudar(inst, "falha", motivo, limpeza_pendente=limpar)


def _limpar(inst):
    """Remove do host o que pertence a esta operacao (nunca a base ou outras VMs)."""
    try:
        agente.excluir(inst.nome, inst.op_id)
    except (agente.AgenteIndisponivel, agente.ResultadoDesconhecido):
        return
    except agente.AgenteErro as e:
        log.warning("limpeza %s: %s", inst.nome, e)
        if e.codigo not in ("op_divergente", "fora_do_escopo"):
            return
    inst.limpeza_pendente = False
    inst.detalhe = (inst.detalhe + " · recursos parciais removidos do host")[:200]
    inst.save(update_fields=["limpeza_pendente", "detalhe", "atualizada"])
    _evento(inst, "sistema", "", "limpeza de provisionamento", "ok", "clone parcial removido")


def _consultar_confirmado(nome):
    """Consulta a VM; se o host disser que ela nao existe, confirma de novo antes de concluir."""
    vm = agente.consultar(nome)
    if vm is None:
        time.sleep(3)
        vm = agente.consultar(nome)
    return vm


def _passo(inst):
    e = inst.estado
    if e == "solicitada":
        mudar(inst, "em_criacao", "Clonando a imagem-base (clone vinculado ao snapshot)")
        return 0

    if e == "em_criacao":
        vm = agente.consultar(inst.nome)           # reconcilia antes de (re)clonar
        if vm is None:
            try:
                vm = agente.criar(inst)
            except agente.AgenteErro as err:
                _falhar(inst, f"Agente recusou a clonagem: {err.mensagem}",
                        limpar=err.status >= 500)
                return 0
        elif vm.get("op_id") != inst.op_id:
            _falhar(inst, "Ja existe outra VM com este nome no host", limpar=False)
            return 0
        mudar(inst, "iniciando", "Clone criado; ligando em modo headless", vbox_uuid=vm.get("uuid") or "")
        return 0

    if e == "iniciando":
        vm = _consultar_confirmado(inst.nome)
        if vm is None:
            _falhar(inst, "A VM nao esta mais registrada no host", limpar=False)
            return 0
        if vm["estado_vbox"] != "running":
            agente.iniciar(inst.nome)
            _anotar(inst, "Ligando a VM (headless)")
            return 3
        if _desde(inst) > ESPERA_PRONTIDAO:
            _falhar(inst, "Desktop nao ficou pronto em 6 min (sem IP ou sem RDP)", limpar=False)
            return 0
        ip = vm.get("ip")
        if not ip:
            _anotar(inst, "VM ligada; aguardando endereco (DHCP da rede host-only)")
            return 3
        if not (convidado.porta_aberta(ip, 22) and convidado.porta_aberta(ip, 3389)):
            _anotar(inst, f"VM ligada em {ip}; aguardando SSH e RDP do convidado")
            return 3
        if not inst.personalizada:
            login = convidado.login_para(inst.proprietario.username)
            visto = convidado.definir_usuario(ip, inst.impressao_host, login, secrets.token_urlsafe(12))
            inst.impressao_host, inst.usuario_desktop, inst.personalizada = visto, login, True
            inst.save(update_fields=["impressao_host", "usuario_desktop", "personalizada", "atualizada"])
        info = convidado.informacoes(ip, inst.impressao_host)
        if info.get("xrdp") != "active":
            _anotar(inst, "xrdp ainda nao esta ativo no convidado")
            return 3
        agora = timezone.now()
        inst.medido = {**inst.medido, "convidado": {
            "nproc": info.get("nproc"), "memoria_total_mb": info.get("memoria_total_mb"),
            "memoria_usada_mb": info.get("memoria_usada_mb"), "sistema": info.get("sistema", ""),
            "coletado_em": agora.isoformat()}}
        _catalogo_pelo_convidado(inst, info.get("sistema", ""))
        mudar(inst, "disponivel",
              f"Desktop verificado: RDP 3389 aberto, xrdp ativo, hostname {info.get('hostname')}",
              ip=ip, hostname=str(info.get("hostname", ""))[:40], pronta_em=agora,
              segundos_ate_pronta=round((agora - (inst.inicio_ciclo or inst.criada)).total_seconds(), 1))
        return 0

    if e == "desligando":
        vm = _consultar_confirmado(inst.nome)
        if vm is None:
            _falhar(inst, "A VM nao esta mais registrada no host", limpar=False)
            return 0
        if vm["estado_vbox"] in ("poweroff", "aborted", "saved"):
            mudar(inst, "desligada", "Desligada; CPU/memoria liberadas, disco mantido")
            return 0
        if not inst.detalhe.startswith("ACPI"):
            agente.desligar(inst.nome)
            _anotar(inst, "ACPI enviado; aguardando o convidado desligar")
        elif _desde(inst) > ESPERA_ACPI and "forcado" not in inst.detalhe:
            agente.desligar(inst.nome, forcar=True)
            _anotar(inst, "ACPI sem resposta em 90 s: desligamento forcado")
        return 3

    if e == "em_exclusao":
        agente.excluir(inst.nome, inst.op_id)
        mudar(inst, "excluida", "VM e disco removidos do host", excluida_em=timezone.now(),
              ip=None, limpeza_pendente=False)
        return 0
    return 10


# ------------------------------------------------------------------ reconciliacao e indicadores
_cache = {"dados": None, "ok_em": 0.0, "erro": "", "trava": threading.Lock()}


def inventario(max_idade=4):
    """Inventario do host com cache curto; marca dado desatualizado apos 3 ciclos (15 s)."""
    with _cache["trava"]:
        if time.time() - _cache["ok_em"] > max_idade:
            try:
                _cache["dados"] = agente.inventario()
                _cache["ok_em"] = time.time()
                _cache["erro"] = ""
            except Exception as e:
                _cache["erro"] = type(e).__name__
        idade = time.time() - _cache["ok_em"] if _cache["ok_em"] else None
        return {"dados": _cache["dados"], "idade_s": round(idade, 1) if idade is not None else None,
                "desatualizado": idade is None or idade > 15, "erro": _cache["erro"]}


def reconciliar():
    """Compara banco e host. Corrige o que e seguro e aponta o resto."""
    inv = inventario(max_idade=0)
    if not inv["dados"] or inv["desatualizado"]:
        return {"ok": False}
    no_host = {v["nome"]: v for v in inv["dados"]["instancias"]}
    for inst in Instancia.objects.filter(estado__in=("disponivel", "desligada")):
        vm = no_host.get(inst.nome)
        if vm is None:
            mudar(inst, "falha", "Reconciliacao: VM ausente no host")
        elif inst.estado == "disponivel" and vm["estado_vbox"] != "running":
            mudar(inst, "desligada", f"Reconciliacao: VM {vm['estado_vbox']} no host")
        elif inst.estado == "desligada" and vm["estado_vbox"] == "running":
            _anotar(inst, "Reconciliacao: ligada fora do console (sem reserva)")
        if vm is not None and vm.get("medido"):
            inst.medido = {**inst.medido, "host": vm["medido"],
                           "host_coletado_em": inv["dados"]["host"].get("coletado_em")}
            inst.save(update_fields=["medido", "atualizada"])
    conhecidas = set(Instancia.objects.exclude(estado="excluida").values_list("nome", flat=True))
    return {"ok": True, "orfas": sorted(set(no_host) - conhecidas)}
