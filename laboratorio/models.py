import uuid

from django.conf import settings
from django.db import models


class Imagem(models.Model):
    """Imagem-base versionada (VM desligada + snapshot no host)."""
    codigo = models.SlugField(max_length=40, unique=True)
    nome = models.CharField(max_length=80)
    versao = models.CharField(max_length=20)
    vm_base = models.CharField(max_length=60)
    snapshot = models.CharField(max_length=40)
    sistema = models.CharField(max_length=120)
    aplicacoes = models.CharField(max_length=200, blank=True)
    sha256_disco = models.CharField(max_length=64, blank=True)
    disco_mb = models.PositiveIntegerField(default=0)
    ativa = models.BooleanField(default=True)
    criada = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.nome} {self.versao}"


class Perfil(models.Model):
    """Perfil de CPU/memoria admitido no host."""
    codigo = models.SlugField(max_length=20, unique=True)
    nome = models.CharField(max_length=60)
    cpus = models.PositiveSmallIntegerField()
    memoria_mb = models.PositiveIntegerField()
    ativo = models.BooleanField(default=True)

    class Meta:
        ordering = ["memoria_mb"]

    def __str__(self):
        return f"{self.nome} ({self.cpus} vCPU / {self.memoria_mb} MiB)"


class Capacidade(models.Model):
    """Linha unica (id=1): limites do host para reserva. Tambem serve de trava de admissao."""
    max_ativas = models.PositiveSmallIntegerField(default=1)
    cpus_reservaveis = models.PositiveSmallIntegerField(default=2)
    memoria_reservavel_mb = models.PositiveIntegerField(default=1024)
    max_registradas = models.PositiveSmallIntegerField(default=3)
    contador = models.PositiveIntegerField(default=0)

    @classmethod
    def atual(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class Cota(models.Model):
    usuario = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    max_instancias = models.PositiveSmallIntegerField(default=1)
    max_memoria_mb = models.PositiveIntegerField(default=1024)


class Instancia(models.Model):
    ESTADOS = [(e, e) for e in (
        "solicitada", "em_criacao", "iniciando", "disponivel", "desligando",
        "desligada", "falha", "em_exclusao", "excluida")]
    # Estados que reservam CPU/memoria do host
    RESERVAM = ("solicitada", "em_criacao", "iniciando", "disponivel", "desligando")
    # Estados que ainda ocupam disco / contam na cota de instancias
    EXISTENTES = RESERVAM + ("desligada", "falha", "em_exclusao")
    PENDENTES = ("solicitada", "em_criacao", "iniciando", "desligando", "em_exclusao")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    nome = models.CharField(max_length=40, unique=True)
    op_id = models.CharField(max_length=32, unique=True)
    proprietario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    imagem = models.ForeignKey(Imagem, on_delete=models.PROTECT)
    perfil = models.ForeignKey(Perfil, on_delete=models.PROTECT)
    cpus = models.PositiveSmallIntegerField()
    memoria_mb = models.PositiveIntegerField()
    estado = models.CharField(max_length=15, choices=ESTADOS, default="solicitada", db_index=True)
    detalhe = models.CharField(max_length=200, blank=True)
    mac = models.CharField(max_length=12, unique=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    vbox_uuid = models.CharField(max_length=36, blank=True)
    impressao_host = models.CharField(max_length=60, blank=True)
    hostname = models.CharField(max_length=40, blank=True)
    usuario_desktop = models.CharField(max_length=20, blank=True)
    personalizada = models.BooleanField(default=False)
    limpeza_pendente = models.BooleanField(default=False)
    criada = models.DateTimeField(auto_now_add=True)
    atualizada = models.DateTimeField(auto_now=True)
    pronta_em = models.DateTimeField(null=True, blank=True)
    segundos_ate_pronta = models.FloatField(null=True, blank=True)
    inicio_ciclo = models.DateTimeField(null=True, blank=True)
    excluida_em = models.DateTimeField(null=True, blank=True)
    medido = models.JSONField(default=dict, blank=True)
    correlacao = models.CharField(max_length=32, blank=True)

    class Meta:
        ordering = ["-criada"]

    def __str__(self):
        return self.nome


class Transicao(models.Model):
    instancia = models.ForeignKey(Instancia, on_delete=models.PROTECT, related_name="transicoes")
    de = models.CharField(max_length=15)
    para = models.CharField(max_length=15)
    instante = models.DateTimeField(auto_now_add=True)
    usuario = models.CharField(max_length=150)
    detalhe = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-id"]
