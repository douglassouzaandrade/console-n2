"""Agente do laboratorio virtual (executa no computador fisico, ao lado do VirtualBox).

Recebe do backend do console (Debian) somente operacoes delimitadas sobre as VMs do
projeto: inventariar, clonar a imagem-base, iniciar, consultar, desligar e excluir.

Seguranca:
  * escuta apenas no IP da rede host-only e aceita somente os IPs de origem configurados;
  * cada requisicao e assinada com HMAC-SHA256 (segredo compartilhado fora do Git),
    com carimbo de tempo (+-60 s) e nonce de uso unico;
  * nomes, MACs, perfis e identificadores sao validados por expressao regular/faixa;
  * VBoxManage e chamado com lista de argumentos (sem shell) e com timeout;
  * so mexe em VMs cujo nome comeca pelo prefixo E cuja descricao tem a marca "lab-n2;".
    A imagem-base e as VMs existentes (Debian, Lubuntu) nunca sao alteradas.

Somente biblioteca padrao do Python 3.11+.
"""
import configparser
import ctypes
import hashlib
import hmac
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSAO = "1.0.0"
AQUI = os.path.dirname(os.path.abspath(__file__))
CONF = os.environ.get("LAB_AGENTE_CONF", os.path.join(AQUI, "agente.ini"))

RE_NOME = re.compile(r"^LAB-[a-z0-9]{1,16}-[0-9a-f]{6}$")
RE_OP = re.compile(r"^[0-9a-f]{32}$")
RE_MAC = re.compile(r"^080027[0-9A-F]{6}$")
RE_DONO = re.compile(r"^[a-z0-9_.-]{1,30}$")
MARCA = "lab-n2;"

log = logging.getLogger("agente")


class Erro(Exception):
    def __init__(self, status, codigo, mensagem):
        super().__init__(mensagem)
        self.status, self.codigo, self.mensagem = status, codigo, mensagem


def carregar_conf():
    c = configparser.ConfigParser()
    if not c.read(CONF, encoding="utf-8-sig"):
        sys.exit(f"Arquivo de configuracao nao encontrado: {CONF}")
    a = c["agente"]
    with open(a["segredo_arquivo"], encoding="utf-8-sig") as f:
        segredo = f.read().strip()
    if len(segredo) < 32:
        sys.exit("Segredo muito curto (minimo 32 caracteres)")
    return {
        "escuta": a.get("escuta", "192.168.56.1"),
        "porta": a.getint("porta", 8770),
        "origens": {x.strip() for x in a.get("origens", "192.168.56.10").split(",") if x.strip()},
        "segredo": segredo.encode(),
        "vbox": a.get("vboxmanage", r"C:\Program Files\Oracle\VirtualBox\VBoxManage.exe"),
        "pasta": a["pasta_instancias"],
        "base": a.get("base_vm", "BASE-LINUX-v1"),
        "snapshot": a.get("base_snapshot", "v1"),
        "hostonly": a.get("rede_hostonly", "VirtualBox Host-Only Ethernet Adapter"),
        "max_registradas": a.getint("max_registradas", 3),
        "cpus_max": a.getint("cpus_max", 2),
        "mem_min": a.getint("memoria_min_mb", 512),
        "mem_max": a.getint("memoria_max_mb", 2048),
    }


C = None
_TRAVA = threading.Lock()          # uma operacao de escrita no VirtualBox por vez
_NONCES = {}
_NONCES_TRAVA = threading.Lock()


# ---------------------------------------------------------------- VBoxManage
def vbox(*args, timeout=120):
    cmd = [C["vbox"], *args]
    t0 = time.monotonic()
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        log.warning("timeout: %s", args[:2])
        raise Erro(504, "timeout_vbox", f"VBoxManage {args[0]} excedeu {timeout}s")
    log.info("vbox %s -> %s (%.1fs)", " ".join(args[:2]), r.returncode, time.monotonic() - t0)
    return r.returncode, r.stdout, r.stderr


def info_vm(nome):
    cod, out, _ = vbox("showvminfo", nome, "--machinereadable", timeout=30)
    if cod != 0:
        return None
    d = {}
    for linha in out.splitlines():
        if "=" in linha:
            k, v = linha.split("=", 1)
            d[k.strip('"')] = v.strip('"')
    return d


def vms_registradas():
    _, out, _ = vbox("list", "vms", timeout=30)
    nomes = []
    for linha in out.splitlines():
        m = re.match(r'^"(.+)" \{([0-9a-f-]+)\}$', linha.strip())
        if m:
            nomes.append((m.group(1), m.group(2)))
    return nomes


def eh_do_projeto(nome, info):
    return (RE_NOME.match(nome) is not None and nome != C["base"]
            and info is not None and info.get("description", "").startswith(MARCA))


def descricao(info):
    campos = {}
    for parte in info.get("description", "")[len(MARCA):].split(";"):
        if "=" in parte:
            k, v = parte.split("=", 1)
            campos[k] = v
    return campos


def ip_da_concessao(mac):
    mac_fmt = ":".join(mac[i:i + 2] for i in range(0, 12, 2)).lower()
    cod, out, _ = vbox("dhcpserver", "findlease", f"--interface={C['hostonly']}",
                       f"--mac-address={mac_fmt}", timeout=15)
    if cod != 0:
        return None
    m = re.search(r"IP Address:\s*([\d.]+)", out)
    return m.group(1) if m else None


def metricas_vm(nome):
    cod, out, _ = vbox("metrics", "query", nome,
                       "CPU/Load/User,CPU/Load/Kernel,RAM/Usage/Used", timeout=15)
    r = {}
    if cod == 0:
        for linha in out.splitlines():
            p = linha.split()
            if len(p) >= 3 and p[0] == nome:
                r[p[1]] = " ".join(p[2:])
    return r


def resumo(nome, info):
    est = info.get("VMState", "desconhecido")
    mac = info.get("macaddress1", "")
    d = descricao(info)
    r = {"nome": nome, "uuid": info.get("UUID"), "estado_vbox": est,
         "cpus": int(info.get("cpus", 0)), "memoria_mb": int(info.get("memory", 0)),
         "mac": mac, "op_id": d.get("op"), "dono": d.get("dono"), "imagem": d.get("imagem"),
         "ip": None, "medido": {}}
    if est == "running":
        r["ip"] = ip_da_concessao(mac) if mac else None
        r["medido"] = metricas_vm(nome)
    return r


# ---------------------------------------------------------------- host
class _MEMSTATUS(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def _tempos_cpu():
    ocioso, kernel, usuario = (ctypes.c_ulonglong() for _ in range(3))
    ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(ocioso), ctypes.byref(kernel), ctypes.byref(usuario))
    return ocioso.value, kernel.value + usuario.value


def metricas_host():
    r = {"fonte": "agente no host Windows (GetSystemTimes, GlobalMemoryStatusEx, disk_usage)",
         "coletado_em": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "nucleos_logicos": os.cpu_count()}
    if os.name == "nt":
        o1, t1 = _tempos_cpu(); time.sleep(0.5); o2, t2 = _tempos_cpu()
        r["cpu_percent"] = round(100.0 * (1 - (o2 - o1) / max(t2 - t1, 1)), 1)
        m = _MEMSTATUS(); m.dwLength = ctypes.sizeof(m)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        r["memoria_total_mb"] = m.ullTotalPhys // 1048576
        r["memoria_livre_mb"] = m.ullAvailPhys // 1048576
    u = shutil.disk_usage(C["pasta"])
    r["disco_livre_mb"] = u.free // 1048576
    r["disco_total_mb"] = u.total // 1048576
    return r


# ---------------------------------------------------------------- operacoes
def _validar_instancia(nome):
    if not RE_NOME.match(nome or ""):
        raise Erro(400, "nome_invalido", "Nome de instancia invalido")
    info = info_vm(nome)
    for _ in range(3):              # showvminfo falha por instantes enquanto a VM abre sessao (startvm)
        if info is not None:
            break
        time.sleep(1)
        info = info_vm(nome)
    if info is None:
        raise Erro(404, "nao_encontrada", "Instancia nao registrada no VirtualBox")
    if not eh_do_projeto(nome, info):
        raise Erro(403, "fora_do_escopo", "A VM nao pertence ao laboratorio")
    return info


def op_criar(corpo):
    nome, op, mac, dono = corpo.get("nome"), corpo.get("op_id"), corpo.get("mac"), corpo.get("dono")
    cpus, mem = corpo.get("cpus"), corpo.get("memoria_mb")
    if not RE_NOME.match(nome or "") or not RE_OP.match(op or "") or not RE_MAC.match(mac or "") \
            or not RE_DONO.match(dono or ""):
        raise Erro(400, "parametro_invalido", "nome, op_id, mac ou dono invalido")
    if not isinstance(cpus, int) or not 1 <= cpus <= C["cpus_max"]:
        raise Erro(400, "parametro_invalido", "cpus fora da faixa")
    if not isinstance(mem, int) or not C["mem_min"] <= mem <= C["mem_max"] or mem % 256:
        raise Erro(400, "parametro_invalido", "memoria fora da faixa")
    with _TRAVA:
        info = info_vm(nome)
        if info is not None:                       # repeticao da mesma operacao: idempotente
            if eh_do_projeto(nome, info) and descricao(info).get("op") == op:
                return 200, {"repetida": True, **resumo(nome, info)}
            raise Erro(409, "nome_em_uso", "Ja existe outra VM com esse nome")
        nossas = [n for n, _ in vms_registradas() if RE_NOME.match(n)]
        if len(nossas) >= C["max_registradas"]:
            raise Erro(409, "limite_host", "Limite de instancias registradas no host atingido")
        base = info_vm(C["base"])
        if base is None or base.get("VMState") != "poweroff":
            raise Erro(409, "base_indisponivel", "Imagem-base ausente ou ligada")
        cod, _, err = vbox("clonevm", C["base"], "--snapshot", C["snapshot"], "--options", "link",
                           "--name", nome, "--basefolder", C["pasta"], "--register", timeout=300)
        if cod != 0:
            raise Erro(502, "clone_falhou", err.strip()[-300:])
        marca = f"{MARCA}op={op};dono={dono};imagem={C['base']}/{C['snapshot']};criada={int(time.time())}"
        cod, _, err = vbox("modifyvm", nome, "--cpus", str(cpus), "--memory", str(mem),
                           "--nic1", "hostonly", "--hostonlyadapter1", C["hostonly"],
                           "--macaddress1", mac, "--nic2", "none", "--description", marca, timeout=60)
        if cod != 0:  # limpa o clone parcial desta operacao
            vbox("unregistervm", nome, "--delete", timeout=120)
            raise Erro(502, "configuracao_falhou", err.strip()[-300:])
        return 201, resumo(nome, info_vm(nome))


def op_iniciar(nome):
    with _TRAVA:
        info = _validar_instancia(nome)
        if info.get("VMState") == "running":
            return 200, resumo(nome, info)
        cod, _, err = vbox("startvm", nome, "--type", "headless", timeout=120)
        if cod != 0:
            raise Erro(502, "inicio_falhou", err.strip()[-300:])
        vbox("metrics", "setup", "--period", "5", "--samples", "1", nome, timeout=15)
        return 200, resumo(nome, info_vm(nome))


def op_desligar(nome, forcar):
    with _TRAVA:
        info = _validar_instancia(nome)
        if info.get("VMState") not in ("running", "paused"):
            return 200, resumo(nome, info)
        acao = "poweroff" if forcar else "acpipowerbutton"
        cod, _, err = vbox("controlvm", nome, acao, timeout=60)
        if cod != 0:
            raise Erro(502, "desligar_falhou", err.strip()[-300:])
        return 202, resumo(nome, info_vm(nome))


def op_excluir(nome, op):
    with _TRAVA:
        info = _validar_instancia(nome)
        if not RE_OP.match(op or "") or descricao(info).get("op") != op:
            raise Erro(409, "op_divergente", "A instancia nao corresponde a operacao informada")
        if info.get("VMState") in ("running", "paused"):
            vbox("controlvm", nome, "poweroff", timeout=60)
            for _ in range(20):
                if (info_vm(nome) or {}).get("VMState") == "poweroff":
                    break
                time.sleep(1)
        cod, _, err = vbox("unregistervm", nome, "--delete", timeout=180)
        if cod != 0:
            raise Erro(502, "exclusao_falhou", err.strip()[-300:])
        return 200, {"nome": nome, "excluida": True}


def op_inventario():
    vms = []
    for nome, _ in vms_registradas():
        if RE_NOME.match(nome):
            info = info_vm(nome)
            if eh_do_projeto(nome, info):
                vms.append(resumo(nome, info))
    base = info_vm(C["base"]) or {}
    _, versao, _ = vbox("--version", timeout=15)
    return 200, {"host": metricas_host(), "virtualbox": versao.strip(), "instancias": vms,
                 "base": {"nome": C["base"], "snapshot": C["snapshot"],
                          "estado_vbox": base.get("VMState", "ausente")},
                 "limites": {"max_registradas": C["max_registradas"], "cpus_max": C["cpus_max"],
                             "memoria_max_mb": C["mem_max"]}}


# ---------------------------------------------------------------- HTTP
def verificar_assinatura(metodo, caminho, cab, corpo):
    try:
        ts = int(cab.get("X-Lab-Ts", "0"))
    except ValueError:
        ts = 0
    nonce = cab.get("X-Lab-Nonce", "")
    assinatura = cab.get("X-Lab-Assinatura", "")
    if abs(time.time() - ts) > 60 or not re.fullmatch(r"[0-9a-f]{32}", nonce):
        raise Erro(401, "nao_autenticado", "Carimbo de tempo ou nonce invalido")
    msg = f"{metodo}\n{caminho}\n{ts}\n{nonce}\n{hashlib.sha256(corpo).hexdigest()}".encode()
    esperado = hmac.new(C["segredo"], msg, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(esperado, assinatura):
        raise Erro(401, "nao_autenticado", "Assinatura invalida")
    agora = time.time()
    with _NONCES_TRAVA:
        for n in [n for n, t in _NONCES.items() if agora - t > 120]:
            del _NONCES[n]
        if nonce in _NONCES:
            raise Erro(401, "nao_autenticado", "Nonce repetido")
        _NONCES[nonce] = agora


class Tratador(BaseHTTPRequestHandler):
    server_version = "agente-lab/" + VERSAO
    sys_version = ""

    def log_message(self, fmt, *args):
        log.info("%s %s", self.client_address[0], fmt % args)

    def _responder(self, status, dados):
        b = json.dumps(dados, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _tratar(self, metodo):
        try:
            if self.client_address[0] not in C["origens"]:
                raise Erro(403, "origem_negada", "Origem nao autorizada")
            tam = int(self.headers.get("Content-Length") or 0)
            if tam > 4096:
                raise Erro(413, "corpo_grande", "Corpo acima de 4 KiB")
            corpo = self.rfile.read(tam) if tam else b""
            verificar_assinatura(metodo, self.path, self.headers, corpo)
            dados = json.loads(corpo) if corpo else {}
            if not isinstance(dados, dict):
                raise Erro(400, "json_invalido", "Corpo deve ser um objeto JSON")
            partes = [p for p in self.path.split("?")[0].split("/") if p]
            if partes[:1] != ["v1"]:
                raise Erro(404, "rota", "Rota inexistente")
            p = partes[1:]
            if metodo == "GET" and p == ["saude"]:
                return self._responder(200, {"ok": True, "versao": VERSAO})
            if metodo == "GET" and p == ["inventario"]:
                return self._responder(*op_inventario())
            if metodo == "POST" and p == ["instancias"]:
                return self._responder(*op_criar(dados))
            if len(p) >= 2 and p[0] == "instancias":
                nome = p[1]
                if metodo == "GET" and len(p) == 2:
                    return self._responder(200, resumo(nome, _validar_instancia(nome)))
                if metodo == "POST" and p[2:] == ["iniciar"]:
                    return self._responder(*op_iniciar(nome))
                if metodo == "POST" and p[2:] == ["desligar"]:
                    return self._responder(*op_desligar(nome, bool(dados.get("forcar"))))
                if metodo == "DELETE" and len(p) == 2:
                    return self._responder(*op_excluir(nome, dados.get("op_id")))
            raise Erro(404, "rota", "Rota inexistente")
        except Erro as e:
            log.warning("%s %s -> %s %s", metodo, self.path, e.status, e.codigo)
            self._responder(e.status, {"erro": e.codigo, "mensagem": e.mensagem})
        except json.JSONDecodeError:
            self._responder(400, {"erro": "json_invalido", "mensagem": "JSON invalido"})
        except Exception:
            log.exception("erro interno")
            self._responder(500, {"erro": "interno", "mensagem": "Erro interno do agente"})

    def do_GET(self):
        self._tratar("GET")

    def do_POST(self):
        self._tratar("POST")

    def do_DELETE(self):
        self._tratar("DELETE")


def main():
    global C
    C = carregar_conf()
    logging.basicConfig(filename=os.path.join(AQUI, "agente.log"), level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    os.makedirs(C["pasta"], exist_ok=True)
    srv = ThreadingHTTPServer((C["escuta"], C["porta"]), Tratador)
    log.info("agente %s escutando em %s:%s, origens %s", VERSAO, C["escuta"], C["porta"], C["origens"])
    srv.serve_forever()


if __name__ == "__main__":
    main()
