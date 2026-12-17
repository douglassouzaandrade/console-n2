import base64
import hashlib
import os
import re
import time

import paramiko

HOST = os.environ.get("SSH_HOST", "192.168.100.10")
USUARIO = os.environ.get("SSH_USER", "consoleops")
CHAVE = os.environ.get("SSH_KEY", "")
IMPRESSAO = os.environ.get("SSH_HOSTKEY_SHA256", "")
NOME_OK = re.compile(r"^[a-z0-9]([a-z0-9-]{0,30}[a-z0-9])?$")


class IdentidadeInvalida(Exception):
    pass


def _conectar():
    t = paramiko.Transport((HOST, 22))
    t.banner_timeout = 10
    t.start_client(timeout=10)
    k = t.get_remote_server_key()
    visto = base64.b64encode(hashlib.sha256(k.asbytes()).digest()).decode().rstrip("=")
    if not IMPRESSAO or visto != IMPRESSAO:
        t.close()
        raise IdentidadeInvalida("Impressao digital do servidor nao confere")
    pkey = paramiko.Ed25519Key.from_private_key_file(CHAVE)
    t.auth_publickey(USUARIO, pkey)
    return t


def _exec(t, comando):
    canal = t.open_session(timeout=20)
    canal.settimeout(20)
    canal.exec_command(comando)
    saida = canal.makefile("r").read().decode("utf-8", errors="replace").strip()
    erro = canal.makefile_stderr("r").read().decode("utf-8", errors="replace").strip()
    codigo = canal.recv_exit_status()
    canal.close()
    return codigo, saida, erro


def informacoes():
    t = _conectar()
    try:
        _, user, _ = _exec(t, "whoami")
        _, nome, _ = _exec(t, "hostnamectl --static")
        _, ips, _ = _exec(t, "ip -br addr")
        return {"usuario": user, "hostname": nome, "ips": ips,
                "impressao": "SHA256:" + IMPRESSAO}
    finally:
        t.close()


def alterar_hostname(novo):
    if not NOME_OK.match(novo or ""):
        raise ValueError("Nome invalido")
    t = _conectar()
    try:
        _, anterior, _ = _exec(t, "hostnamectl --static")
        codigo, _, erro = _exec(t, f"sudo -n /usr/local/sbin/console-hostname {novo}")
        _, atual, _ = _exec(t, "hostnamectl --static")
        return {"anterior": anterior, "atual": atual, "codigo": codigo,
                "ok": codigo == 0 and atual == novo}
    finally:
        t.close()


SERVICOS_LOG = ("apache", "vsftpd", "postfix", "dovecot", "named", "ssh", "repositorio")


def consultar_logs(servico, linhas):
    if servico not in SERVICOS_LOG:
        raise ValueError("Servico invalido")
    linhas = int(linhas)
    if not 1 <= linhas <= 200:
        raise ValueError("Linhas invalido")
    t = _conectar()
    try:
        codigo, saida, erro = _exec(
            t, f"sudo -n /usr/local/sbin/console-logs {servico} {linhas}")
        return {"codigo": codigo, "saida": saida, "erro": erro}
    finally:
        t.close()


ACOES_SERVICO = ("start", "stop", "restart")
SERVICOS_CTL = ("apache2", "vsftpd", "postfix", "dovecot", "named", "ssh")


def executar_servico(acao, servico):
    if acao not in ACOES_SERVICO or servico not in SERVICOS_CTL:
        raise ValueError("Acao ou servico invalido")
    t = _conectar()
    try:
        codigo, saida, erro = _exec(
            t, f"sudo -n /usr/local/sbin/console-servico {acao} {servico}")
        return {"codigo": codigo, "erro": erro}
    finally:
        t.close()


ACOES_SERVICO = ("start", "stop", "restart")
SERVICOS_CTL = ("apache2", "vsftpd", "postfix", "dovecot", "named", "ssh")


def executar_servico(acao, servico):
    if acao not in ACOES_SERVICO or servico not in SERVICOS_CTL:
        raise ValueError("Acao ou servico invalido")
    t = _conectar()
    try:
        codigo, saida, erro = _exec(
            t, f"sudo -n /usr/local/sbin/console-servico {acao} {servico}")
        return {"codigo": codigo, "erro": erro}
    finally:
        t.close()


# servico -> (parametro, minimo, maximo, rotulo)
CONFIG = {
    "vsftpd": ("max_per_ip", 1, 20, "Conexões FTP por IP"),
    "postfix": ("message_size_limit", 1000000, 50000000, "Tamanho máximo de mensagem (bytes)"),
    "dovecot": ("mail_max_userip_connections", 1, 50, "Conexões IMAP por usuário e IP"),
    "ssh": ("MaxAuthTries", 1, 10, "Tentativas de autenticação SSH por conexão"),
}


def configuracao(acao, servico, arg=""):
    if servico not in CONFIG or acao not in ("show", "apply", "restore"):
        raise ValueError("Parametros invalidos")
    if acao == "apply" and not re.fullmatch(r"\d{1,8}", arg):
        raise ValueError("Valor invalido")
    if acao == "restore" and not re.fullmatch(r"\d{14}", arg):
        raise ValueError("Versao invalida")
    t = _conectar()
    try:
        codigo, saida, erro = _exec(
            t, f"sudo -n /usr/local/sbin/console-config {acao} {servico} {arg}".strip())
    finally:
        t.close()
    r = {"codigo": codigo, "saida": saida, "erro": erro}
    if servico == "ssh" and acao in ("apply", "restore") and codigo == 0:
        r.update(_confirmar_ssh())
    return r


def _confirmar_ssh():
    """Depois de mudar o sshd: so confirma se uma NOVA conexao (chave + identidade) funcionar.

    Sem confirmacao, o timer armado pelo console-config restaura a versao anterior em 90 s,
    sem depender deste processo nem do canal SSH.
    """
    try:
        t2 = _conectar()
        try:
            c, out, _ = _exec(t2, "sudo -n /usr/local/sbin/console-config confirm ssh")
        finally:
            t2.close()
        if c == 0 and "confirmada" in out:
            return {"confirmado": True}
    except Exception:
        pass
    return {"confirmado": False, "codigo": 3,
            "erro": "Nova conexao SSH nao confirmada; rollback automatico em ate 90 s"}


def configuracao_estado():
    """Valor atual dos tres parametros, numa unica conexao."""
    t = _conectar()
    try:
        r = {}
        for s in CONFIG:
            codigo, saida, _ = _exec(t, f"sudo -n /usr/local/sbin/console-config show {s}")
            r[s] = saida if codigo == 0 else None
        return r
    finally:
        t.close()


def dns_listar():
    import json
    t = _conectar()
    try:
        c, out, err = _exec(t, "sudo -n /usr/local/sbin/console-dns list")
        if c != 0:
            raise RuntimeError(err or "Erro ao listar zona DNS")
        return json.loads(out)
    finally:
        t.close()


def dns_executar(args):
    import shlex
    cmd = "sudo -n /usr/local/sbin/console-dns " + " ".join(shlex.quote(str(a)) for a in args)
    t = _conectar()
    try:
        c, out, err = _exec(t, cmd)
        return {"codigo": c, "saida": out.strip(), "erro": err.strip()}
    finally:
        t.close()


DHCP_ACOES = ("leases", "reservas", "config", "versoes", "add", "alter", "del", "restore")
_ARG_DHCP = re.compile(r"^[0-9a-z:.\-]{1,40}$")


def dhcp(acao, *args):
    if acao not in DHCP_ACOES or not all(_ARG_DHCP.match(x) for x in args):
        raise ValueError("Parametros invalidos")
    t = _conectar()
    try:
        return _exec(t, " ".join(["sudo -n /usr/local/sbin/console-dhcp", acao, *args]))
    finally:
        t.close()


def dhcp_info():
    import json
    t = _conectar()
    try:
        r = {}
        for a in ("leases", "reservas", "config", "versoes"):
            codigo, saida, _ = _exec(t, f"sudo -n /usr/local/sbin/console-dhcp {a}")
            r[a] = json.loads(saida) if codigo == 0 and saida else None
        return r
    finally:
        t.close()


REPO_ACOES = ("estado", "verificar", "publicar", "remover")
_ARG_REPO = re.compile(r"^[a-z0-9][a-z0-9+.\-]{0,63}$")


def repo(acao, *args):
    if acao not in REPO_ACOES or not all(_ARG_REPO.match(x) for x in args):
        raise ValueError("Parametros invalidos")
    t = _conectar()
    try:
        return _exec(t, " ".join(["sudo -n /usr/local/sbin/console-repo", acao, *args]))
    finally:
        t.close()


def repo_publicar(dados):
    """Transfere o .deb por SFTP para a entrada da conta tecnica e publica."""
    import uuid
    nome = uuid.uuid4().hex + ".deb"
    t = _conectar()
    try:
        sftp = paramiko.SFTPClient.from_transport(t)
        with sftp.open(f"/home/consoleops/entrada/{nome}", "wb") as f:
            f.write(dados)
        sftp.chmod(f"/home/consoleops/entrada/{nome}", 0o600)
        sftp.close()
        return _exec(t, f"sudo -n /usr/local/sbin/console-repo publicar {nome}")
    finally:
        t.close()


REPO_ACOES = ("estado", "verificar", "publicar", "remover")
_ARG_REPO = re.compile(r"^[a-z0-9][a-z0-9+.\-]{0,63}$")


def repo(acao, *args):
    if acao not in REPO_ACOES or not all(_ARG_REPO.match(x) for x in args):
        raise ValueError("Parametros invalidos")
    t = _conectar()
    try:
        return _exec(t, " ".join(["sudo -n /usr/local/sbin/console-repo", acao, *args]))
    finally:
        t.close()


def repo_publicar(dados):
    """Transfere o .deb por SFTP para a entrada da conta tecnica e publica."""
    import uuid
    nome = uuid.uuid4().hex + ".deb"
    t = _conectar()
    try:
        sftp = paramiko.SFTPClient.from_transport(t)
        with sftp.open(f"/home/consoleops/entrada/{nome}", "wb") as f:
            f.write(dados)
        sftp.chmod(f"/home/consoleops/entrada/{nome}", 0o600)
        sftp.close()
        return _exec(t, f"sudo -n /usr/local/sbin/console-repo publicar {nome}")
    finally:
        t.close()


def fila_postfix():
    """Resumo da fila do Postfix (postqueue -j: uma linha JSON por mensagem)."""
    import json
    try:
        t = _conectar()
        try:
            c, out, _ = _exec(t, "/usr/sbin/postqueue -j")
        finally:
            t.close()
        if c != 0:
            return {"ok": False}
        msgs = [json.loads(l) for l in out.splitlines() if l.strip().startswith("{")]
        por = {}
        for m in msgs:
            q = m.get("queue_name", "?")
            por[q] = por.get(q, 0) + 1
        return {"ok": True, "total": len(msgs), "por_fila": por}
    except Exception:
        return {"ok": False}
