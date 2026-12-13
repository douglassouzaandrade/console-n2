"""Personalizacao e verificacao do desktop provisionado, por SSH com chave dedicada.

A conta "provisor" do convidado so pode executar /usr/local/sbin/lab-personaliza
(sudoers restrito). A impressao digital do host e registrada na primeira conexao
(as chaves sao geradas no primeiro boot de cada clone) e exigida nas seguintes.
"""
import base64
import hashlib
import json
import os
import re
import socket

import paramiko

CHAVE = os.environ.get("LAB_PROVISAO_KEY", "")
USUARIO = "provisor"
RE_LOGIN = re.compile(r"^[a-z][a-z0-9]{0,15}$")
RESERVADOS = {"root", "labadmin", "provisor", "xrdp", "daemon", "bin", "sys", "nobody"}


class ConvidadoErro(Exception):
    pass


def porta_aberta(ip, porta, timeout=3):
    try:
        with socket.create_connection((ip, porta), timeout=timeout):
            return True
    except OSError:
        return False


def login_para(username):
    base = re.sub(r"[^a-z0-9]", "", username.lower())[:16]
    if not base or not base[0].isalpha():
        base = ("u" + base)[:16]
    return base if RE_LOGIN.match(base) and base not in RESERVADOS else "aluno"


def _conectar(ip, impressao_esperada):
    t = paramiko.Transport((ip, 22))
    t.banner_timeout = 15
    t.start_client(timeout=15)
    k = t.get_remote_server_key()
    visto = base64.b64encode(hashlib.sha256(k.asbytes()).digest()).decode().rstrip("=")
    if impressao_esperada and visto != impressao_esperada:
        t.close()
        raise ConvidadoErro("Impressao digital do desktop mudou: conexao recusada")
    t.auth_publickey(USUARIO, paramiko.Ed25519Key.from_private_key_file(CHAVE))
    return t, visto


def _exec(t, args, entrada=None):
    c = t.open_session(timeout=20)
    c.settimeout(60)
    c.exec_command("sudo -n /usr/local/sbin/lab-personaliza " + " ".join(args))
    if entrada is not None:
        c.sendall(entrada.encode())
        c.shutdown_write()
    saida = c.makefile("r").read().decode("utf-8", "replace").strip()
    codigo = c.recv_exit_status()
    c.close()
    return codigo, saida


def informacoes(ip, impressao):
    """hostname, nproc, memoria e xrdp vistos de DENTRO do desktop."""
    t, visto = _conectar(ip, impressao)
    try:
        codigo, saida = _exec(t, ["info"])
        if codigo != 0:
            raise ConvidadoErro("lab-personaliza info falhou")
        d = json.loads(saida)
        d["impressao"] = visto
        return d
    finally:
        t.close()


def definir_usuario(ip, impressao, login, senha):
    if not RE_LOGIN.match(login) or login in RESERVADOS:
        raise ConvidadoErro("Login invalido")
    t, visto = _conectar(ip, impressao)
    try:
        codigo, _ = _exec(t, ["usuario", login], entrada=senha + "\n")
        if codigo != 0:
            raise ConvidadoErro("Nao foi possivel definir o usuario do desktop")
        return visto
    finally:
        t.close()
