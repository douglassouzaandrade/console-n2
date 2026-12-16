"""Testes automatizados do laboratorio virtual (agente e convidado simulados).

Os mocks isolam a logica de admissao, autorizacao e maquina de estados; NAO substituem
os testes reais T-VDI-01..04 com o VirtualBox (ver docs/laboratorio/testes.md).
"""
import importlib.util
import hashlib
import hmac
import json
import os
import time
from pathlib import Path
from unittest import mock

from django.contrib.auth.models import Group, User
from django.test import TestCase, override_settings

from painel.models import Evento

from . import agente, servico
from .models import Capacidade, Instancia, Perfil


class HostFalso:
    """Simula o agente: guarda VMs por nome e conta clonagens."""
    def __init__(self):
        self.vms, self.clones, self.fora = {}, 0, False
        self.timeout_no_criar = False

    def _chk(self):
        if self.fora:
            raise agente.AgenteIndisponivel("connection refused")

    def consultar(self, nome):
        self._chk()
        return self.vms.get(nome)

    def criar(self, inst):
        self._chk()
        self.clones += 1
        self.vms[inst.nome] = {"nome": inst.nome, "uuid": "u-" + inst.nome, "estado_vbox": "poweroff",
                               "op_id": inst.op_id, "ip": None, "medido": {}}
        if self.timeout_no_criar:
            self.timeout_no_criar = False
            raise agente.ResultadoDesconhecido("timeout")
        return self.vms[inst.nome]

    def iniciar(self, nome):
        self._chk()
        self.vms[nome].update(estado_vbox="running", ip="192.168.56.101")
        return self.vms[nome]

    def desligar(self, nome, forcar=False):
        self._chk()
        self.vms[nome].update(estado_vbox="poweroff", ip=None)
        return self.vms[nome]

    def excluir(self, nome, op_id):
        self._chk()
        self.vms.pop(nome, None)
        return {"excluida": True}


def _rodar_ate(estado_final, limite=30):
    for _ in range(limite):
        servico.rodada()
        if Instancia.objects.filter(estado=estado_final).exists():
            return True
    return False


@override_settings(SESSION_COOKIE_SECURE=False, CSRF_COOKIE_SECURE=False)
class LaboratorioTestes(TestCase):
    def setUp(self):
        for g in ("administrador", "operador", "leitor"):
            Group.objects.get_or_create(name=g)
        self.op1 = User.objects.create_user("operador1", password="x")
        self.op1.groups.add(Group.objects.get(name="operador"))
        self.op2 = User.objects.create_user("operador2", password="x")
        self.op2.groups.add(Group.objects.get(name="operador"))
        self.leitor = User.objects.create_user("leitor1", password="x")
        self.leitor.groups.add(Group.objects.get(name="leitor"))
        self.host = HostFalso()
        p = [mock.patch.object(agente, n, getattr(self.host, n))
             for n in ("consultar", "criar", "iniciar", "desligar", "excluir")]
        p += [mock.patch.object(servico, "acordar", lambda: None),
              mock.patch("laboratorio.convidado.porta_aberta", return_value=True),
              mock.patch("laboratorio.convidado.definir_usuario", return_value="IMPRESSAO"),
              mock.patch("laboratorio.convidado.informacoes", return_value={
                  "hostname": "lab-abc123", "nproc": 1, "memoria_total_mb": 700,
                  "memoria_usada_mb": 300, "xrdp": "active",
                  "sistema": "Ubuntu 26.04.1 LTS"})]
        for x in p:
            x.start()
            self.addCleanup(x.stop)

    def _pedir(self, user, perfil="basico", op=None):
        return servico.solicitar(user, "operador", "lubuntu2504-lxqt", perfil, op or os.urandom(16).hex(), "c" * 32)

    def test_fluxo_completo_ate_disponivel_e_exclusao(self):
        inst, nova = self._pedir(self.op1)
        self.assertTrue(nova)
        self.assertTrue(_rodar_ate("disponivel"))
        img = Instancia.objects.get(pk=inst.pk).imagem
        self.assertEqual(img.nome, "Lubuntu 26.04 LTS Desktop")      # catalogo pelo /etc/os-release
        self.assertTrue(img.sistema.startswith("Ubuntu 26.04.1 LTS"))
        inst.refresh_from_db()
        self.assertEqual(inst.ip, "192.168.56.101")
        self.assertEqual(inst.usuario_desktop, "operador1")
        self.assertIsNotNone(inst.segundos_ate_pronta)
        estados = list(inst.transicoes.order_by("id").values_list("para", flat=True))
        self.assertEqual(estados, ["solicitada", "em_criacao", "iniciando", "disponivel"])
        servico.desligar(inst, self.op1)
        self.assertTrue(_rodar_ate("desligada"))
        self.assertEqual(servico.reservado()["memoria_mb"], 0)   # desligar libera a reserva
        servico.excluir(Instancia.objects.get(pk=inst.pk), self.op1)
        self.assertTrue(_rodar_ate("excluida"))
        self.assertNotIn(inst.nome, self.host.vms)

    def test_repeticao_nao_duplica(self):
        op = "a" * 32
        i1, n1 = self._pedir(self.op1, op=op)
        i2, n2 = self._pedir(self.op1, op=op)
        self.assertEqual(i1.pk, i2.pk)
        self.assertFalse(n2)
        _rodar_ate("disponivel")
        self.assertEqual(self.host.clones, 1)

    def test_cota_e_capacidade(self):
        self._pedir(self.op1)
        with self.assertRaises(servico.Recusa) as c:          # cota: 1 instancia por usuario
            self._pedir(self.op1)
        self.assertEqual(c.exception.codigo, "cota_excedida")
        with self.assertRaises(servico.Recusa) as c:          # host: 1 ativa
            self._pedir(self.op2)
        self.assertEqual(c.exception.codigo, "sem_capacidade")
        self.assertEqual(Instancia.objects.count(), 1)

    def test_perfil_acima_da_capacidade(self):
        Capacidade.objects.filter(pk=1).update(memoria_reservavel_mb=512)
        with self.assertRaises(servico.Recusa) as c:
            self._pedir(self.op1)
        self.assertEqual(c.exception.codigo, "sem_capacidade")

    def test_timeout_na_clonagem_reconcilia_sem_duplicar(self):
        self.host.timeout_no_criar = True
        self._pedir(self.op1)
        self.assertTrue(_rodar_ate("disponivel"))
        self.assertEqual(self.host.clones, 1)

    def test_agente_fora_do_ar_e_retomada(self):
        inst, _ = self._pedir(self.op1)
        servico.rodada()                         # solicitada -> em_criacao
        self.host.fora = True
        servico.rodada()
        inst.refresh_from_db()
        self.assertEqual(inst.estado, "em_criacao")
        self.assertIn("Aguardando o agente", inst.detalhe)
        self.host.fora = False                   # agente volta: retoma do estado gravado
        self.assertTrue(_rodar_ate("disponivel"))
        self.assertEqual(self.host.clones, 1)

    def test_falha_do_clone_limpa_parcial(self):
        def criar_falha(inst):
            self.host.vms[inst.nome] = {"nome": inst.nome, "op_id": inst.op_id, "estado_vbox": "poweroff"}
            raise agente.AgenteErro(502, "configuracao_falhou", "erro simulado")
        with mock.patch.object(agente, "criar", criar_falha):
            self._pedir(self.op1)
            servico.rodada(); servico.rodada()
        inst = Instancia.objects.get()
        self.assertEqual(inst.estado, "falha")
        self.assertEqual(servico.reservado()["instancias"], 0)  # reserva liberada
        servico.rodada()                                         # limpeza
        self.assertNotIn(inst.nome, self.host.vms)
        self.assertFalse(Instancia.objects.get().limpeza_pendente)

    def test_outro_usuario_nao_acessa(self):
        inst, _ = self._pedir(self.op1)
        self.client.force_login(self.op2)
        for acao in ("acesso", "desligar", "excluir"):
            r = self.client.post(f"/api/lab/{inst.pk}/{acao}/")
            self.assertEqual(r.status_code, 404)
        self.assertTrue(Evento.objects.filter(usuario="operador2", resultado="negado").exists())
        r = self.client.get("/api/lab/info/")
        self.assertEqual(r.json()["instancias"], [])

    def test_leitor_nao_solicita(self):
        self.client.force_login(self.leitor)
        r = self.client.post("/api/lab/solicitar/", {"imagem": "lubuntu2504-lxqt", "perfil": "basico",
                                                     "op_id": "b" * 32})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(Instancia.objects.count(), 0)
        self.assertTrue(Evento.objects.filter(usuario="leitor1", resultado="negado").exists())

    def test_api_solicitar_e_info(self):
        self.client.force_login(self.op1)
        with mock.patch.object(servico, "inventario", return_value={
                "dados": None, "idade_s": None, "desatualizado": True, "erro": "AgenteIndisponivel"}):
            r = self.client.post("/api/lab/solicitar/", {"imagem": "lubuntu2504-lxqt", "perfil": "basico",
                                                         "op_id": "c" * 32})
            self.assertEqual(r.status_code, 202)
            d = self.client.get("/api/lab/info/").json()
        self.assertTrue(d["host_desatualizado"])
        self.assertEqual(d["instancias"][0]["estado"], "solicitada")
        self.assertEqual(d["capacidade"]["reservado"]["memoria_mb"], 768)


class AgenteAssinaturaTestes(TestCase):
    """Testa a verificacao HMAC do agente do host (arquivo infra/agente-host/agente_lab.py)."""
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        caminho = Path(__file__).resolve().parent.parent / "infra" / "agente-host" / "agente_lab.py"
        spec = importlib.util.spec_from_file_location("agente_lab", caminho)
        cls.ag = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.ag)
        cls.ag.C = {"segredo": b"s" * 40}

    def _cab(self, metodo, caminho, corpo, ts=None, nonce=None, segredo=b"s" * 40):
        ts = str(int(ts or time.time()))
        nonce = nonce or os.urandom(16).hex()
        msg = f"{metodo}\n{caminho}\n{ts}\n{nonce}\n{hashlib.sha256(corpo).hexdigest()}".encode()
        return {"X-Lab-Ts": ts, "X-Lab-Nonce": nonce,
                "X-Lab-Assinatura": hmac.new(segredo, msg, hashlib.sha256).hexdigest()}

    def test_assinatura_valida_e_replay(self):
        cab = self._cab("POST", "/v1/instancias", b"{}")
        self.ag.verificar_assinatura("POST", "/v1/instancias", cab, b"{}")
        with self.assertRaises(self.ag.Erro):                    # mesmo nonce de novo
            self.ag.verificar_assinatura("POST", "/v1/instancias", cab, b"{}")

    def test_recusa_segredo_errado_corpo_alterado_e_relogio(self):
        with self.assertRaises(self.ag.Erro):
            self.ag.verificar_assinatura("GET", "/v1/saude", self._cab("GET", "/v1/saude", b"", segredo=b"x" * 40), b"")
        cab = self._cab("POST", "/v1/instancias", b'{"cpus":1}')
        with self.assertRaises(self.ag.Erro):
            self.ag.verificar_assinatura("POST", "/v1/instancias", cab, b'{"cpus":2}')
        with self.assertRaises(self.ag.Erro):
            self.ag.verificar_assinatura("GET", "/v1/saude", self._cab("GET", "/v1/saude", b"", ts=time.time() - 300), b"")

    def test_validacao_de_nomes(self):
        self.assertTrue(self.ag.RE_NOME.match("LAB-operador1-a1b2c3"))
        for ruim in ("BASE-LINUX-v1", "Debian", "LAB-x-a1b2c3;rm", "LAB-../x-a1b2c3", "lab-x-a1b2c3"):
            self.assertIsNone(self.ag.RE_NOME.match(ruim))
        self.assertIsNone(self.ag.RE_MAC.match("0800271234"))


class AgenteForaDoArTestes(TestCase):
    def test_sem_conexao_e_indisponivel_e_nada_e_enviado(self):
        """Agente parado (porta fechada) -> AgenteIndisponivel, nunca ResultadoDesconhecido."""
        import socket as so
        s = so.socket()
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
        s.close()                                   # porta livre e sem ninguem escutando
        with mock.patch.object(agente, "URL", f"http://127.0.0.1:{porta}"), \
                mock.patch.object(agente.urllib.request, "urlopen") as urlopen:
            with self.assertRaises(agente.AgenteIndisponivel):
                agente.chamar("POST", "/v1/instancias/x/desligar", {})
            urlopen.assert_not_called()
