import email
import imaplib
import os
import smtplib
import time
from email.header import decode_header, make_header
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

HOST = os.environ.get("MAIL_HOST", "192.168.100.10")
DOMINIO = "empresa.test"

# Contas de teste autorizadas (usuario IMAP -> variavel com a senha)
CONTAS = {
    "aluno": "MAIL_PASS_ALUNO",
    "suporte": "MAIL_PASS_SUPORTE",
}


def conta_valida(nome):
    return nome in CONTAS


def contas_do_usuario(user):
    """Caixas atribuidas EXPLICITAMENTE ao usuario (grupo caixa_<conta>).

    Ser administrador nao da acesso automatico a nenhuma caixa: a atribuicao e feita
    no cadastro de usuarios (admin do Django), por grupo.
    """
    nomes = set(user.groups.filter(name__startswith="caixa_").values_list("name", flat=True))
    return [c for c in CONTAS if f"caixa_{c}" in nomes]


def _senha(conta):
    return os.environ.get(CONTAS[conta], "")


def _imap(conta):
    m = imaplib.IMAP4(HOST, 143, timeout=10)
    m.login(conta, _senha(conta))
    return m


def _nome_pasta_enviados(m):
    """Descobre o nome real da pasta Enviados (Sent, Enviados...)."""
    tipo, linhas = m.list()
    for l in linhas or []:
        txt = l.decode(errors="replace")
        if "\\Sent" in txt:
            return txt.rsplit(' ', 1)[-1].strip('"')
    for l in linhas or []:
        txt = l.decode(errors="replace")
        nome = txt.rsplit(' ', 1)[-1].strip('"')
        if nome.lower() in ("sent", "enviados"):
            return nome
    return "Sent"


def _decodificar(valor):
    try:
        return str(make_header(decode_header(valor or "")))
    except Exception:
        return valor or ""


def enviar(conta, destino, assunto, corpo):
    """Envia por SMTP e depois salva copia em Enviados por IMAP.

    Devolve etapas separadas: smtp_ok e copia_ok. Se o SMTP aceitou, a
    mensagem NUNCA e reenviada automaticamente.
    """
    resultado = {"smtp_ok": False, "copia_ok": False,
                 "erro_smtp": None, "erro_copia": None}
    msg = EmailMessage()
    msg["From"] = f"{conta}@{DOMINIO}"
    msg["To"] = destino
    msg["Subject"] = assunto
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=DOMINIO)
    msg.set_content(corpo)

    # Etapa 1: SMTP (aceitacao pelo servidor)
    try:
        with smtplib.SMTP(HOST, 25, timeout=10) as s:
            s.send_message(msg)
        resultado["smtp_ok"] = True
    except Exception:
        resultado["erro_smtp"] = "Falha no envio SMTP"
        return resultado

    # Etapa 2: copia em Enviados (IMAP APPEND)
    try:
        m = _imap(conta)
        try:
            pasta = _nome_pasta_enviados(m)
            m.append(pasta, "\\Seen", imaplib.Time2Internaldate(time.time()),
                     msg.as_bytes())
            resultado["pasta_enviados"] = pasta
            resultado["copia_ok"] = True
        finally:
            try:
                m.logout()
            except Exception:
                pass
    except Exception:
        resultado["erro_copia"] = "Mensagem enviada, mas a copia em Enviados falhou"
    return resultado


def listar(conta, pasta="INBOX", limite=20):
    """Lista as ultimas mensagens de INBOX ou de Enviados."""
    m = _imap(conta)
    try:
        if pasta == "ENVIADOS":
            pasta = _nome_pasta_enviados(m)
        tipo, _ = m.select(f'"{pasta}"', readonly=True)
        if tipo != "OK":
            return {"pasta": pasta, "mensagens": []}
        tipo, dados = m.uid("search", None, "ALL")
        uids = (dados[0].split() if dados and dados[0] else [])[-limite:]
        itens = []
        for uid in reversed(uids):
            tipo, d = m.uid("fetch", uid,
                            "(BODY.PEEK[HEADER.FIELDS (FROM TO SUBJECT DATE)])")
            if tipo != "OK" or not d or not d[0]:
                continue
            h = email.message_from_bytes(d[0][1])
            itens.append({
                "uid": uid.decode(),
                "de": _decodificar(h.get("From")),
                "para": _decodificar(h.get("To")),
                "assunto": _decodificar(h.get("Subject")),
                "data": h.get("Date", ""),
            })
        return {"pasta": pasta, "mensagens": itens}
    finally:
        try:
            m.logout()
        except Exception:
            pass


def ler(conta, uid, pasta="INBOX"):
    """Abre uma mensagem (texto puro)."""
    m = _imap(conta)
    try:
        if pasta == "ENVIADOS":
            pasta = _nome_pasta_enviados(m)
        m.select(f'"{pasta}"', readonly=True)
        tipo, d = m.uid("fetch", uid, "(BODY.PEEK[])")
        if tipo != "OK" or not d or not d[0]:
            return None
        msg = email.message_from_bytes(d[0][1])
        corpo = ""
        if msg.is_multipart():
            for parte in msg.walk():
                if parte.get_content_type() == "text/plain":
                    corpo = parte.get_payload(decode=True).decode(
                        parte.get_content_charset() or "utf-8", errors="replace")
                    break
        else:
            corpo = msg.get_payload(decode=True).decode(
                msg.get_content_charset() or "utf-8", errors="replace")
        return {"de": _decodificar(msg.get("From")),
                "para": _decodificar(msg.get("To")),
                "assunto": _decodificar(msg.get("Subject")),
                "data": msg.get("Date", ""), "corpo": corpo}
    finally:
        try:
            m.logout()
        except Exception:
            pass
