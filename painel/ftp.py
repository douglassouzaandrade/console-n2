import hashlib
import io
import os
import re
import time
from ftplib import FTP, all_errors

HOST = os.environ.get("FTP_HOST", "192.168.100.10")
USER = os.environ.get("FTP_USER", "ftpuser")
SENHA = os.environ.get("FTP_PASS", "")
PASTA = "arquivos"
LIMITE = 5 * 1024 * 1024  # 5 MB
NOME_OK = re.compile(r"^[A-Za-z0-9_-]+\.(pdf|txt|png|jpg|jpeg)$")


def _conectar():
    f = FTP(timeout=10)
    f.connect(HOST, 21)
    f.login(USER, SENHA)
    f.set_pasv(True)
    f.cwd(PASTA)
    return f


def nome_valido(nome):
    return bool(NOME_OK.match(nome or ""))


def listar():
    f = _conectar()
    try:
        f.voidcmd("TYPE I")
        nomes = f.nlst()
        itens = []
        for nome in nomes:
            nome = nome.split("/")[-1]
            if nome_valido(nome):
                try:
                    tam = f.size(nome)
                except all_errors:
                    continue
                itens.append({"nome": nome, "tamanho": tam or 0})
        return sorted(itens, key=lambda i: i["nome"])
    finally:
        try:
            f.quit()
        except all_errors:
            pass

def enviar(nome, dados):
    """Envia bytes ao vsftpd por FTP. Devolve resultado com hash e duracao."""
    inicio = time.perf_counter()
    f = _conectar()
    try:
        f.storbinary(f"STOR {nome}", io.BytesIO(dados))
    finally:
        try:
            f.quit()
        except all_errors:
            pass
    return {
        "nome": nome,
        "tamanho": len(dados),
        "sha256_enviado": hashlib.sha256(dados).hexdigest(),
        "duracao_ms": round((time.perf_counter() - inicio) * 1000, 1),
    }


def baixar(nome):
    buf = io.BytesIO()
    f = _conectar()
    try:
        f.retrbinary(f"RETR {nome}", buf.write)
    finally:
        try:
            f.quit()
        except all_errors:
            pass
    return buf.getvalue()
