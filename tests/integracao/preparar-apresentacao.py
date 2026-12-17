# Prepara a zona DNS para a apresentacao PELA API DO CONSOLE (auditado como administrador):
# - cria mail.empresa.test -> 192.168.100.10 (nome usado pelo Postfix, pelo site e pelos clientes de e-mail)
# - remove os registros de teste antigos app/appp -> 192.168.100.55
# Tudo fica versionado na aba DNS e pode ser restaurado.
import json, subprocess
from django.test import Client
from django.contrib.auth.models import User as U

adm = U.objects.get(username="douglas")
c = Client(HTTP_HOST="192.168.100.10"); c.force_login(adm)
regs = c.get("/api/dns/info/", secure=True).json().get("registros", [])
tem = {(r["nome"], r["tipo"], r["valor"]) for r in regs}


def op(dados):
    r = c.post("/api/dns/operar/", dados, secure=True)
    print(dados["op"], dados["nome"], dados["tipo"], dados["valor"], "->", r.status_code, r.json())


if ("mail", "A", "192.168.100.10") not in tem:
    op({"op": "add", "nome": "mail", "tipo": "A", "valor": "192.168.100.10"})
for nome in ("app", "appp"):
    for (n, t, v) in sorted(tem):
        if n == nome and t == "A":
            op({"op": "del", "nome": n, "tipo": t, "valor": v})
for n in ("mail", "site", "correio", "app"):
    out = subprocess.run(["dig", "+short", "@192.168.100.10", f"{n}.empresa.test"], capture_output=True, text=True).stdout.strip()
    print(f"{n}.empresa.test -> {out or 'NXDOMAIN'}")
