import subprocess
import time
from collections import deque
from datetime import datetime

import psutil

SERVICOS = [
    ("apache2", "Apache", "HTTP", 80),
    ("vsftpd", "vsftpd", "FTP", 21),
    ("postfix", "Postfix", "SMTP", 25),
    ("dovecot", "Dovecot", "IMAP", 143),
    ("ssh", "OpenSSH", "SSH", 22),
    ("named", "BIND 9", "DNS", 53),
    ("kea-dhcp4-server", "Kea DHCPv4", "DHCP (UDP)", 67),
]
UDP = {67}   # DHCP nao tem TCP: saude = socket UDP escutando na porta


def udp_escutando(porta):
    try:
        return any(c.laddr and c.laddr.port == porta for c in psutil.net_connections(kind="udp4"))
    except Exception:
        return False

# Historico em memoria (vale so durante a execucao)
HISTORICO = deque(maxlen=180)  # 180 amostras x 5 s = 15 min


def porta_aberta(porta, host="192.168.100.10"):
    """Saude de aplicacao: conexao TCP na porta do servico."""
    import socket
    try:
        with socket.create_connection((host, porta), timeout=2):
            return True
    except OSError:
        return False


def estado_servico(unidade):
    """Estado de UMA unidade por vez, com comando fixo (sem shell)."""
    try:
        r = subprocess.run(
            ["systemctl", "show", unidade, "-p", "ActiveState", "-p", "SubState"],
            capture_output=True, text=True, timeout=3,
        )
        campos = dict(l.split("=", 1) for l in r.stdout.splitlines() if "=" in l)
        ativo = campos.get("ActiveState", "")
        if ativo == "active":
            return "ativo"
        if ativo == "failed":
            return "falha"
        if ativo in ("inactive", "deactivating"):
            return "inativo"
        return "desconhecido"
    except Exception:
        return "desconhecido"


def coletar():
    servicos = [
        {"unidade": u, "nome": n, "protocolo": p, "porta": porta,
         "estado": estado_servico(u),
         "saude": "responde" if (udp_escutando(porta) if porta in UDP else porta_aberta(porta))
                  else "sem resposta"}
        for u, n, p, porta in SERVICOS
    ]
    mem = psutil.virtual_memory()
    disco = psutil.disk_usage("/")
    cpu = psutil.cpu_percent(interval=0.5)
    amostra = {
        "servidor": "Debian 192.168.100.10",
        "instante": datetime.now().strftime("%H:%M:%S"),
        "epoch": time.time(),
        "cpu_percent": cpu,
        "mem_percent": mem.percent,
        "mem_usada_mb": round((mem.total - mem.available) / 1024**2),
        "mem_total_mb": round(mem.total / 1024**2),
        "disco_usado_gb": round(disco.used / 1024**3, 1),
        "disco_total_gb": round(disco.total / 1024**3, 1),
        "disco_percent": disco.percent,
        "uptime_h": round((time.time() - psutil.boot_time()) / 3600, 1),
        "servicos": servicos,
    }
    HISTORICO.append({"t": amostra["instante"], "cpu": cpu, "mem": mem.percent})
    return amostra
