# Regressao do console (todas as abas, menos ligar laboratorio) contra os servicos REAIS do Debian.
# Roda no Debian via "manage.py shell". Cada alteracao feita aqui e desfeita no fim do proprio teste.
# Sessoes abertas com force_login (sem senha); o resto passa pelo mesmo backend que o navegador usa.
import json, os, re, shutil, subprocess, time, hashlib, urllib.request
from django.test import Client
from django.contrib.auth.models import User as U
from django.core.files.uploadedfile import SimpleUploadedFile
from painel.models import Evento
from painel import ssh as sshmod

T0 = time.strftime("%Y%m%d%H%M%S")
RES = []


def res(id_, nome, ok, det=""):
    RES.append((id_, nome, bool(ok), str(det)[:160]))
    print(("PASSOU " if ok else "FALHOU ") + f"[{id_}] {nome}: {str(det)[:160]}", flush=True)


def cli(u):
    c = Client(HTTP_HOST="192.168.100.10", REMOTE_ADDR="192.168.100.20")
    c.force_login(u)
    return c


def js(r):
    try:
        return r.json()
    except Exception:
        return {}


def dig(nome, tipo="A", tcp=False):
    if not shutil.which("dig"):
        return None, "sem dig"
    cmd = ["dig", "@192.168.100.10", nome, tipo, "+time=2", "+tries=1"] + (["+tcp"] if tcp else [])
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout
    st = re.search(r"status: (\w+)", out)
    resp = [l.split()[-1] for l in out.splitlines() if l and not l.startswith(";") and f"\t{tipo}\t" in l]
    return (st.group(1) if st else "?"), resp


admin = U.objects.filter(is_superuser=True, username="douglas").first() or U.objects.filter(is_superuser=True).first()
oper = U.objects.get(username="operador1")
leit = U.objects.get(username="leitor1")
A, O, L = cli(admin), cli(oper), cli(leit)
anon = Client(HTTP_HOST="192.168.100.10")
print("usuarios:", admin.username, oper.username, leit.username, "| inicio", T0, flush=True)

print("\n== 1. Sessao, paginas e menu")
r = anon.get("/", secure=True)
res("T-SEG", "sem sessao vai para o login", r.status_code == 302 and "/login/" in r["Location"], r.status_code)
r = anon.get("/api/dns/info/", secure=True)
res("T-SEG", "API sem sessao nao responde dados", r.status_code in (302, 401, 403), r.status_code)
PAGS = ["/", "/servicos/", "/config/", "/dns/", "/dhcp/", "/laboratorio/", "/repositorio/", "/http/",
        "/arquivos/", "/email/", "/ssh/", "/logs/", "/auditoria/"]
for nome, c, esperado_aud in (("admin", A, 200), ("operador", O, 200), ("leitor", L, 403)):
    falhas = []
    for p in PAGS:
        st = c.get(p, secure=True).status_code
        esp = esperado_aud if p == "/auditoria/" else 200
        if st != esp:
            falhas.append(f"{p}={st}")
    res("T-UI", f"paginas do menu para {nome} (auditoria {esperado_aud})", not falhas, falhas or "todas ok")

print("\n== 2. Monitoramento e servicos")
d = js(A.get("/api/metricas/", secure=True))
res("T-MON", "metricas reais (CPU, memoria, disco, uptime)", d.get("ok"),
    {k: d.get(k) for k in list(d)[:8] if k != "historico"})
kea = next((x for x in d.get("servicos", []) if x["unidade"] == "kea-dhcp4-server"), {})
res("T-MON", "Kea DHCPv4 no painel (ativo, UDP 67 escutando)", kea.get("estado") == "ativo" and kea.get("saude") == "responde", kea)
r = A.post("/api/servicos/acao/", {"servico": "vsftpd", "acao": "restart"}, secure=True)
d = js(r)
tid = d.get("tarefa")
estado = None
for _ in range(40):
    if not tid:
        break
    estado = js(A.get(f"/api/tarefa/{tid}/", secure=True)).get("estado")
    if estado in ("concluida", "falha", "desconhecido"):
        break
    time.sleep(1)
res("T-BASE", "reiniciar vsftpd pelo painel (tarefa acompanhada e confirmada)", estado == "concluida",
    f"HTTP {r.status_code} tarefa {str(tid)[:8]} -> {estado}")
r = A.post("/api/servicos/acao/", {"servico": "bash", "acao": "restart"}, secure=True)
res("T-SEG", "servico fora da lista permitida recusado", r.status_code == 400, r.status_code)

print("\n== 3. HTTP / Apache")
d = js(A.get("/api/http/", secure=True))
res("T-BASE", "teste HTTP do site (resposta 200)", re.search(r"\b200\b", json.dumps(d)) is not None,
    {k: d.get(k) for k in list(d)[:6]})

print("\n== 4. FTP e publicacao")
nome = f"regressao-{T0}.txt"
conteudo = f"teste de regressao N2 {T0}\n".encode()
r = O.post("/api/enviar/", {"arquivo": SimpleUploadedFile(nome, conteudo, "text/plain")}, secure=True)
d = js(r)
res("T-BASE", "upload pelo painel via FTP e recuperacao integra", d.get("ok") and d.get("integro"),
    f"sha256 {str(d.get('sha256_enviado'))[:16]}.. integro={d.get('integro')}")
lst = js(A.get("/api/arquivos/", secure=True))
res("T-BASE", "arquivo aparece na listagem do FTP", nome in json.dumps(lst), "")
r = A.get(f"/baixar/{nome}/", secure=True)
res("T-BASE", "download pelo console igual ao original", r.status_code == 200 and r.content == conteudo,
    hashlib.sha256(r.content).hexdigest()[:16])
try:
    req = urllib.request.Request(f"http://192.168.100.10/arquivos/{nome}", headers={"Host": "site.empresa.test"})
    pub = urllib.request.urlopen(req, timeout=5).read()
    res("T-BASE", "publicado no site sem copia manual (mesmo hash)", pub == conteudo, hashlib.sha256(pub).hexdigest()[:16])
except Exception as e:
    res("T-BASE", "publicado no site sem copia manual", False, e)
r = A.get("/baixar/..%2Fetc%2Fpasswd/", secure=True)
res("T-SEG", "travessia de diretorio no download recusada", r.status_code in (400, 404), r.status_code)
r = O.post("/api/enviar/", {"arquivo": SimpleUploadedFile("meu arquivo.sh", b"x", "text/plain")}, secure=True)
res("T-SEG", "nome/extensao invalidos no upload recusados", r.status_code == 400, js(r).get("erro"))

print("\n== 5. E-mail")
assunto = f"Regressao N2 {T0}"
d = js(O.post("/api/email/enviar/", {"conta": "aluno", "destino": "suporte@empresa.test",
                                    "assunto": assunto, "corpo": "teste automatico"}, secure=True))
res("T-BASE", "envio SMTP aceito", d.get("ok"), {k: d.get(k) for k in list(d)[:5]})
achou = enviado = False
for _ in range(10):
    time.sleep(2)
    achou = assunto in json.dumps(js(O.get("/api/email/listar/?conta=suporte&pasta=INBOX", secure=True)), ensure_ascii=False)
    enviado = assunto in json.dumps(js(O.get("/api/email/listar/?conta=aluno&pasta=ENVIADOS", secure=True)), ensure_ascii=False)
    if achou and enviado:
        break
res("T-BASE", "mensagem entregue na caixa do suporte (IMAP)", achou, "")
res("T-BASE", "copia salva em Enviados do aluno (IMAP)", enviado, "")
r = O.post("/api/email/enviar/", {"conta": "aluno", "destino": "x@gmail.com", "assunto": "a", "corpo": "b"}, secure=True)
res("T-SEG", "destinatario fora da lista recusado", r.status_code == 400, js(r).get("erro"))
r = A.get("/api/email/listar/?conta=aluno&pasta=INBOX", secure=True)
res("T-SEG", "administrador NAO le caixa nao atribuida (aluno)", r.status_code == 403, f"HTTP {r.status_code} {js(r).get('erro')}")
r = L.get("/api/email/listar/?conta=suporte&pasta=INBOX", secure=True)
res("T-SEG", "leitor le a caixa atribuida (suporte)", r.status_code == 200 and js(r).get("ok"), r.status_code)
r = L.get("/api/email/listar/?conta=aluno&pasta=INBOX", secure=True)
res("T-SEG", "leitor nao le caixa nao atribuida (aluno)", r.status_code == 403, r.status_code)
d = js(A.get("/api/email/estado/", secure=True))
sv = {x["unidade"]: x for x in d.get("servicos", [])}
res("T-BASE", "Postfix e Dovecot separados: estado, porta e fila",
    sv.get("postfix", {}).get("responde") and sv.get("dovecot", {}).get("responde") and sv["postfix"].get("fila", {}).get("ok"),
    {k: (v["estado"], v["responde"], v.get("fila")) for k, v in sv.items()})

print("\n== 6. SSH e logs")
d = js(A.get("/api/ssh/info/", secure=True))
res("T-BASE", "SSH por chave com identidade verificada", d.get("ok"), {k: d.get(k) for k in list(d)[:5]})
falhas = []
for s in sshmod.SERVICOS_LOG:
    d = js(A.get(f"/api/logs/?servico={s}&linhas=20", secure=True))
    if not d.get("ok"):
        falhas.append(s)
res("T-LOG", f"logs de {len(sshmod.SERVICOS_LOG)} servicos", not falhas, falhas or "todos ok")
res("T-SEG", "servico de log invalido -> 400", A.get("/api/logs/?servico=root&linhas=20", secure=True).status_code == 400, "")
res("T-SEG", "limite de linhas (500) -> 400", A.get("/api/logs/?servico=ssh&linhas=500", secure=True).status_code == 400, "")

print("\n== 7. Configuracoes (versao, validacao, restauracao)")
info = js(A.get("/api/config/info/", secure=True))
item = next((i for i in info.get("itens", []) if i["servico"] == "vsftpd"), None)
if item and item.get("atual") is not None:
    atual = int(item["atual"])
    novo = atual + 1 if atual < item["max"] else atual - 1
    d = js(A.post("/api/config/aplicar/", {"servico": "vsftpd", "valor": str(novo)}, secure=True))
    res("T-CFG", f"aplicar {item['parametro']} {atual} -> {novo}", d.get("ok") and int(d.get("atual", -1)) == novo, d)
    r = A.post("/api/config/aplicar/", {"servico": "vsftpd", "valor": str(item["max"] + 100)}, secure=True)
    res("T-CFG", "valor fora da faixa recusado", r.status_code == 400, js(r).get("erro"))
    if d.get("versao"):
        d2 = js(A.post("/api/config/restaurar/", {"servico": "vsftpd", "versao": d["versao"]}, secure=True))
        res("T-CFG", "restaurar versao anterior", d2.get("ok") and int(d2.get("atual", -1)) == atual, d2)
else:
    res("T-CFG", "ler configuracao do vsftpd", False, info)
r = O.post("/api/config/aplicar/", {"servico": "vsftpd", "valor": "5"}, secure=True)
res("T-SEG", "operador nao altera configuracao", r.status_code == 403, r.status_code)

print("\n== 7b. SSH: MaxAuthTries com confirmacao por nova conexao, e reinicio controlado")
item = next((i for i in js(A.get("/api/config/info/", secure=True)).get("itens", []) if i["servico"] == "ssh"), None)
if item and item.get("atual") not in (None, ""):
    atual = int(item["atual"])
    novo = 5 if atual != 5 else 4
    d = js(A.post("/api/config/aplicar/", {"servico": "ssh", "valor": str(novo)}, secure=True))
    res("T-CFG-SSH", f"MaxAuthTries {atual} -> {novo} (sshd -t, reload, nova conexao confirmada)",
        d.get("ok") and int(d.get("atual", -1)) == novo, d)
    r = A.post("/api/config/aplicar/", {"servico": "ssh", "valor": "50"}, secure=True)
    res("T-CFG-SSH", "MaxAuthTries fora da faixa (1-10) recusado", r.status_code == 400, js(r).get("erro"))
    if d.get("versao"):
        d2 = js(A.post("/api/config/restaurar/", {"servico": "ssh", "versao": d["versao"]}, secure=True))
        res("T-CFG-SSH", "restaurar MaxAuthTries anterior", d2.get("ok") and int(d2.get("atual", -1)) == atual, d2)
else:
    res("T-CFG-SSH", "ler MaxAuthTries", False, item)
r = A.post("/api/servicos/acao/", {"servico": "ssh", "acao": "restart"}, secure=True)
tid, estado = js(r).get("tarefa"), None
for _ in range(40):
    if not tid:
        break
    estado = js(A.get(f"/api/tarefa/{tid}/", secure=True)).get("estado")
    if estado in ("concluida", "falha", "desconhecido"):
        break
    time.sleep(1)
res("T-SSH", "reiniciar SSH pelo painel (estado e porta 22 confirmados)", estado == "concluida", f"HTTP {r.status_code} -> {estado}")
d = js(A.get("/api/ssh/info/", secure=True))
res("T-SSH", "nova conexao SSH apos o reinicio", d.get("ok"), d.get("hostname"))

print("\n== 8. DNS (T-DNS-01 / T-DNS-02)")
d = js(A.get("/api/dns/info/", secure=True))
res("T-DNS", "estado da zona", d.get("ok"), f"{d.get('zona')} estado={d.get('estado')} saude={d.get('saude')} registros={len(d.get('registros') or [])}")
st, resp = dig("site.empresa.test")
res("T-DNS", "site.empresa.test responde (UDP)", st == "NOERROR" and resp, f"{st} {resp}")
st, resp = dig("site.empresa.test", tcp=True)
res("T-DNS", "site.empresa.test responde (TCP)", st == "NOERROR" and resp, f"{st} {resp}")
rn = f"regr{T0[-6:]}"
d = js(O.post("/api/dns/operar/", {"op": "add", "nome": rn, "tipo": "A", "valor": "192.168.100.99"}, secure=True))
time.sleep(2)
st, resp = dig(f"{rn}.empresa.test")
res("T-DNS-01", f"criar {rn} A 192.168.100.99 pelo console e consultar", d.get("ok") and resp == ["192.168.100.99"], f"{d} -> {st} {resp}")
r = O.post("/api/dns/operar/", {"op": "add", "nome": "Nome Invalido!", "tipo": "A", "valor": "999.1.1.1"}, secure=True)
res("T-DNS-02", "entrada invalida recusada", r.status_code == 400 and not js(r).get("ok"), js(r).get("erro"))
d = js(O.post("/api/dns/operar/", {"op": "del", "nome": rn, "tipo": "A", "valor": "192.168.100.99"}, secure=True))
time.sleep(2)
st, resp = dig(f"{rn}.empresa.test")
res("T-DNS-02", "remover registro e consultar (NXDOMAIN)", d.get("ok") and st == "NXDOMAIN", f"{d} -> {st}")
st, _ = dig("inexistente.empresa.test")
res("T-DNS-02", "nome inexistente -> NXDOMAIN", st == "NXDOMAIN", st)

print("\n== 9. DHCP")
d = js(A.get("/api/dhcp/info/", secure=True))
conc = d.get("concessoes") or []
res("T-DHCP", "concessoes e reservas reais", d.get("ok"),
    f"{len(conc)} concessoes ({sum(c['situacao']=='ativa' for c in conc)} ativas), {len(d.get('reservas') or [])} reservas")
mac = "08:00:27:ee:" + T0[-4:-2] + ":" + T0[-2:]
r = A.post("/api/dhcp/reserva/", {"acao": "add", "mac": mac, "ip": "192.168.100.20"}, secure=True)
res("T-DHCP-02", "reserva em IP ja reservado (conflito) recusada", not js(r).get("ok"), js(r).get("erro"))
r = A.post("/api/dhcp/reserva/", {"acao": "add", "mac": "zz:zz", "ip": "192.168.100.61"}, secure=True)
res("T-DHCP-02", "MAC invalido recusado", r.status_code == 400, js(r).get("erro"))
d = js(A.post("/api/dhcp/reserva/", {"acao": "add", "mac": mac, "ip": "192.168.100.61", "hostname": "regressao"}, secure=True))
ok_add = d.get("ok")
d2 = js(A.get("/api/dhcp/info/", secure=True))
res("T-DHCP-02", f"criar reserva {mac} -> 192.168.100.61", ok_add and mac in json.dumps(d2.get("reservas")).lower(), d)
d = js(A.post("/api/dhcp/reserva/", {"acao": "del", "mac": mac}, secure=True))
d2 = js(A.get("/api/dhcp/info/", secure=True))
res("T-DHCP-02", "remover a reserva de teste", d.get("ok") and mac not in json.dumps(d2.get("reservas")).lower(), d)
r = O.post("/api/dhcp/reserva/", {"acao": "add", "mac": mac, "ip": "192.168.100.62"}, secure=True)
res("T-SEG", "operador nao altera reservas DHCP", r.status_code == 403, r.status_code)

print("\n== 10. Servico exclusivo: repositorio de pacotes")
d = js(A.get("/api/repo/info/", secure=True))
res("T-EXT", "estado do repositorio", d.get("ok"), {k: d.get(k) for k in list(d)[:6]})
d = js(A.post("/api/repo/verificar/", {}, secure=True))
res("T-EXT", "verificacao da assinatura do repositorio", d.get("ok"), {k: d.get(k) for k in list(d)[:6]})

print("\n== 11. Laboratorio (somente consulta; ligar fica para o fim)")
d = js(A.get("/api/lab/info/", secure=True))
res("T-VDI", "catalogo, perfis, capacidade e host", d.get("ok") and d.get("imagens") and len(d.get("perfis") or []) >= 2,
    f"imagem {[(i['nome'], i['sha256']) for i in d.get('imagens', [])]} perfis {len(d.get('perfis') or [])} host_desatualizado={d.get('host_desatualizado')}")

print("\n== 12. Permissoes do leitor (T-SEG) e auditoria (T-AUD)")
negs = {"/api/enviar/": {}, "/api/email/enviar/": {}, "/api/servicos/acao/": {"servico": "vsftpd", "acao": "stop"},
        "/api/config/aplicar/": {"servico": "vsftpd", "valor": "5"}, "/api/dns/operar/": {"op": "add"},
        "/api/dhcp/reserva/": {"acao": "del"}, "/api/repo/publicar/": {}, "/api/lab/solicitar/": {},
        "/api/ssh/alterar/": {"nome": "x"}}
falhas = [p for p, dados in negs.items() if L.post(p, dados, secure=True).status_code != 403]
res("T-SEG", f"leitor recebe 403 em {len(negs)} acoes de escrita", not falhas, falhas or "todas 403")
ini = time.strptime(T0, "%Y%m%d%H%M%S")
desde = time.mktime(ini) - 5
from django.utils import timezone
import datetime
dt = timezone.make_aware(datetime.datetime.fromtimestamp(desde))
ev = Evento.objects.filter(instante__gte=dt)
res("T-AUD", "eventos desta rodada gravados na auditoria", ev.count() >= 20,
    f"{ev.count()} eventos: ok={ev.filter(resultado='ok').count()} falha={ev.filter(resultado='falha').count()} negado={ev.filter(resultado='negado').count()}")
res("T-AUD", "negativas do leitor auditadas", ev.filter(usuario="leitor1", resultado="negado").count() >= len(negs), "")
sens = [e for e in ev if re.search(r"(senha|password|BEGIN .*PRIVATE)", (e.detalhe or "") + (e.acao or ""), re.I)]
res("T-AUD", "nenhum segredo nos detalhes da auditoria", not sens, len(sens))
r = O.get("/auditoria/?q=regressao", secure=True)
res("T-AUD", "operador consulta a auditoria (proprias acoes)", r.status_code == 200, r.status_code)
try:
    Evento.objects.filter(pk=ev.first().pk).delete()
    res("T-AUD", "auditoria imutavel pelo ORM", False, "apagou!")
except Exception as e:
    res("T-AUD", "auditoria imutavel pelo ORM", True, type(e).__name__)

if os.environ.get("PARAR_SSH", "1") == "1":
    print("\n== 13. SSH parado pelo painel e recuperacao independente (ate ~2 min)", flush=True)
    from painel import coleta
    r = A.post("/api/servicos/acao/", {"servico": "ssh", "acao": "stop"}, secure=True)
    tid, estado = js(r).get("tarefa"), None
    for _ in range(30):
        estado = js(A.get(f"/api/tarefa/{tid}/", secure=True)).get("estado") if tid else None
        if estado in ("concluida", "falha", "desconhecido"):
            break
        time.sleep(1)
    parado = coleta.estado_servico("ssh") == "inativo" and not coleta.porta_aberta(22)
    res("T-SSH", "parar SSH pelo painel (porta 22 fechada)", estado == "concluida" and parado, estado)
    t0 = time.time()
    while time.time() - t0 < 180 and not (coleta.estado_servico("ssh") == "ativo" and coleta.porta_aberta(22)):
        time.sleep(3)
    volta = time.time() - t0
    res("T-SSH", "recuperacao independente religou o SSH sozinha", coleta.porta_aberta(22), f"{volta:.0f} s depois da parada")
    d = js(A.get("/api/ssh/info/", secure=True))
    res("T-SSH", "console volta a operar por SSH", d.get("ok"), d.get("hostname"))

ok = sum(1 for x in RES if x[2])
print(f"\nRESUMO: {ok} de {len(RES)} verificacoes passaram")
for x in RES:
    if not x[2]:
        print("  FALHOU", x[0], x[1], "|", x[3])
dados = [{"id": a, "teste": b, "ok": c, "detalhe": d} for a, b, c, d in RES]
print("REGRESSAO_JSON " + json.dumps(dados, ensure_ascii=False))
# evidencia versionavel (sem segredos: so resultados e detalhes curtos)
try:
    import subprocess as _sp
    from django.conf import settings as _st
    _dir = _st.BASE_DIR / "evidencias" / "regressao"
    _dir.mkdir(parents=True, exist_ok=True)
    _commit = _sp.run(["git", "-C", str(_st.BASE_DIR), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    (_dir / f"{T0}.json").write_text(json.dumps({"inicio": T0, "commit": _commit, "passaram": ok, "total": len(RES),
                                                 "resultados": dados}, ensure_ascii=False, indent=1))
    print("evidencia gravada em evidencias/regressao/" + T0 + ".json")
except Exception as _e:
    print("evidencia nao gravada:", _e)
