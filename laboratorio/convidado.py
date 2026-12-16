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


INFO_SEM_SUDO = ("export LC_ALL=C; hostname; nproc; free -m | awk '/^Mem:/{print $2, $3}'; "
                 "echo \"$(systemctl is-active xrdp 2>/dev/null)\"; head -c 60 /etc/lab-n2-imagem 2>/dev/null; echo; "
                 "(. /etc/os-release && echo \"$PRETTY_NAME\")")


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


def _exec(t, args, entrada=None, comando=None):
    c = t.open_session(timeout=20)
    c.settimeout(60)
    c.exec_command(comando or ("sudo -n /usr/local/sbin/lab-personaliza " + " ".join(args)))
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
        try:
            d = json.loads(saida) if codigo == 0 else None
        except ValueError:
            d = None
        if d is None:
            # imagem v1: "info" quebra com locale pt_BR (free imprime "Mem.:");
            # le os mesmos dados sem privilegio (nada aqui exige root)
            codigo, saida = _exec(t, None, comando=INFO_SEM_SUDO)
            linhas = saida.splitlines()
            if codigo != 0 or len(linhas) < 5:
                raise ConvidadoErro("lab-personaliza info falhou")
            total, usada = (linhas[2].split() + ["0", "0"])[:2]
            d = {"hostname": linhas[0], "nproc": int(linhas[1]),
                 "memoria_total_mb": int(total), "memoria_usada_mb": int(usada),
                 "xrdp": linhas[3], "imagem": linhas[4][:60],
                 "sistema": linhas[5][:80] if len(linhas) > 5 else ""}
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
