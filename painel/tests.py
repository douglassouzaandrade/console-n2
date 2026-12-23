"""Testes do painel: protecao do DNS, operacoes recentes e exportacao da auditoria."""
import importlib.machinery
import importlib.util
from pathlib import Path

from django.contrib.auth.models import Group, User
from django.test import TestCase, override_settings

from .models import Evento

RAIZ = Path(__file__).resolve().parent.parent


def _carregar_console_dns():
    caminho = str(RAIZ / "infra" / "sbin" / "console-dns")
    loader = importlib.machinery.SourceFileLoader("console_dns", caminho)
    spec = importlib.util.spec_from_loader("console_dns", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class RegistrosProtegidosTest(TestCase):
    def test_registros_de_infraestrutura_sao_protegidos(self):
        dns = _carregar_console_dns()
        for reg in [("@", "SOA"), ("@", "NS"), ("ns1", "A"),
                    ("site", "A"), ("correio", "A"), ("mail", "A")]:
            self.assertIn(reg, dns.PROTEGIDOS)

    def test_registro_comum_nao_e_protegido(self):
        dns = _carregar_console_dns()
        self.assertNotIn(("demo", "A"), dns.PROTEGIDOS)


@override_settings(SESSION_COOKIE_SECURE=False, CSRF_COOKIE_SECURE=False,
                   SECURE_SSL_REDIRECT=False)
class OperacoesEAuditoriaTest(TestCase):
    def setUp(self):
        for g in ("administrador", "operador", "leitor"):
            Group.objects.get_or_create(name=g)
        self.admin = User.objects.create_user("admin1", password="x")
        self.admin.groups.add(Group.objects.get(name="administrador"))
        self.op1 = User.objects.create_user("operador1", password="x")
        self.op1.groups.add(Group.objects.get(name="operador"))
        self.leitor = User.objects.create_user("leitor1", password="x")
        self.leitor.groups.add(Group.objects.get(name="leitor"))
        Evento.objects.create(usuario="operador1", perfil="operador", recurso="dns/empresa.test",
                              acao="dns adicionar", resultado="ok", correlacao="a1",
                              detalhe="+ demo A 192.168.100.10")
        Evento.objects.create(usuario="admin1", perfil="administrador", recurso="dhcp/kea",
                              acao="dhcp", resultado="falha", correlacao="a2",
                              detalhe="IP dentro da faixa dinamica")
        Evento.objects.create(usuario="admin1", perfil="administrador", recurso="/dns/",
                              acao="GET pagina_dns", resultado="ok", correlacao="a3")

    def _ops(self, user):
        self.client.force_login(user)
        r = self.client.get("/api/operacoes/")
        self.assertEqual(r.status_code, 200)
        return r.json()["operacoes"]

    def test_operacoes_recentes_vem_da_auditoria(self):
        nomes = [o["nome"] for o in self._ops(self.admin)]
        self.assertIn("dns adicionar", nomes)
        self.assertIn("dhcp", nomes)
        self.assertNotIn("GET pagina_dns", nomes)

    def test_operador_ve_so_as_proprias_operacoes(self):
        ops = self._ops(self.op1)
        self.assertTrue(ops)
        self.assertTrue(all(o["usuario"] == "operador1" for o in ops))

    def test_auditoria_exporta_csv(self):
        self.client.force_login(self.admin)
        r = self.client.get("/auditoria/?formato=csv")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r["Content-Type"].startswith("text/csv"))
        texto = r.content.decode("utf-8-sig")
        self.assertTrue(texto.startswith("instante;usuario;perfil;acao"))
        self.assertIn("dns adicionar", texto)

    def test_csv_do_operador_tem_so_as_proprias_acoes(self):
        self.client.force_login(self.op1)
        texto = self.client.get("/auditoria/?formato=csv").content.decode("utf-8-sig")
        self.assertIn("operador1", texto)
        self.assertNotIn("admin1;", texto)

    def test_leitor_nao_exporta_auditoria(self):
        self.client.force_login(self.leitor)
        r = self.client.get("/auditoria/?formato=csv")
        self.assertEqual(r.status_code, 403)
