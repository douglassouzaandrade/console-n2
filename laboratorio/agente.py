"""Cliente do agente do host (camada de comunicacao remota do laboratorio).

Assina cada requisicao com HMAC-SHA256 (segredo em LAB_AGENTE_SEGREDO, fora do Git).
Distingue: resposta de erro do agente (AgenteErro), agente inalcancavel antes do envio
(AgenteIndisponivel) e timeout depois do envio (ResultadoDesconhecido).
"""
import hashlib
import hmac
import json
import os
import secrets
import socket
import time
import urllib.error
import urllib.parse
import urllib.request

URL = os.environ.get("LAB_AGENTE_URL", "http://192.168.56.1:8770")


class AgenteIndisponivel(Exception):
    pass


class ResultadoDesconhecido(Exception):
    pass


class AgenteErro(Exception):
    def __init__(self, status, codigo, mensagem):
        super().__init__(f"{status} {codigo}: {mensagem}")
        self.status, self.codigo, self.mensagem = status, codigo, mensagem


def _segredo():
    s = os.environ.get("LAB_AGENTE_SEGREDO", "")
    if len(s) < 32:
        raise AgenteIndisponivel("Segredo do agente nao configurado")
    return s.encode()


def _conectavel():
    """Sem conexao TCP nada foi enviado: e indisponibilidade, nao resultado desconhecido.

    Com o agente parado o firewall do Windows descarta o SYN (o cliente so ve timeout);
    testar a conexao antes separa "agente fora do ar" de "pedido enviado e sem resposta".
    """
    u = urllib.parse.urlsplit(URL)
    try:
        socket.create_connection((u.hostname, u.port or 80), timeout=4).close()
    except OSError as e:
        raise AgenteIndisponivel(f"sem conexao com {u.hostname}:{u.port} ({e.__class__.__name__})")


def chamar(metodo, caminho, dados=None, timeout=20):
    corpo = json.dumps(dados).encode() if dados is not None else b""
    ts, nonce = str(int(time.time())), secrets.token_hex(16)
    msg = f"{metodo}\n{caminho}\n{ts}\n{nonce}\n{hashlib.sha256(corpo).hexdigest()}".encode()
    req = urllib.request.Request(URL + caminho, data=corpo or None, method=metodo, headers={
        "Content-Type": "application/json", "X-Lab-Ts": ts, "X-Lab-Nonce": nonce,
        "X-Lab-Assinatura": hmac.new(_segredo(), msg, hashlib.sha256).hexdigest()})
    _conectavel()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            d = json.loads(e.read() or b"{}")
        except ValueError:
            d = {}
        if e.code == 401:  # relogio fora de sincronia ou segredo divergente: tratar como indisponivel
            raise AgenteIndisponivel("Agente recusou a autenticacao: " + d.get("mensagem", "401"))
        raise AgenteErro(e.code, d.get("erro", "http"), d.get("mensagem", str(e)))
    except urllib.error.URLError as e:
        if isinstance(e.reason, (socket.timeout, TimeoutError)):
            raise ResultadoDesconhecido("Timeout aguardando o agente")
        raise AgenteIndisponivel(str(e.reason))
    except (socket.timeout, TimeoutError):
        raise ResultadoDesconhecido("Timeout aguardando o agente")
    except ConnectionError as e:
        raise AgenteIndisponivel(str(e))


def saude():
    return chamar("GET", "/v1/saude", timeout=5)[1]


def inventario():
    return chamar("GET", "/v1/inventario", timeout=25)[1]


def consultar(nome):
    """Retorna o resumo da VM ou None se ela nao estiver registrada no host."""
    try:
        return chamar("GET", f"/v1/instancias/{nome}", timeout=20)[1]
    except AgenteErro as e:
        if e.status == 404:
            return None
        raise


def criar(inst):
    return chamar("POST", "/v1/instancias", {
        "nome": inst.nome, "op_id": inst.op_id, "cpus": inst.cpus,
        "memoria_mb": inst.memoria_mb, "mac": inst.mac,
        "dono": inst.proprietario.username.lower()[:30]}, timeout=330)[1]


def iniciar(nome):
    return chamar("POST", f"/v1/instancias/{nome}/iniciar", {}, timeout=130)[1]


def desligar(nome, forcar=False):
    return chamar("POST", f"/v1/instancias/{nome}/desligar", {"forcar": forcar}, timeout=70)[1]


def excluir(nome, op_id):
    try:
        return chamar("DELETE", f"/v1/instancias/{nome}", {"op_id": op_id}, timeout=200)[1]
    except AgenteErro as e:
        if e.status == 404:
            return {"nome": nome, "excluida": True, "ja_ausente": True}
        raise
