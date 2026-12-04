from django.db import models


class EstadoSistema(models.Model):
    """Pares chave/valor da aplicacao (ex.: hostname original)."""
    chave = models.CharField(max_length=50, unique=True)
    valor = models.CharField(max_length=100)
    atualizado_em = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.chave}={self.valor}"


class EventoQuerySet(models.QuerySet):
    def update(self, *a, **k):
        raise PermissionError("Auditoria e imutavel")

    def delete(self):
        raise PermissionError("Auditoria e imutavel")


class Evento(models.Model):
    """Trilha de auditoria: so insercao."""
    usuario = models.CharField(max_length=150)
    perfil = models.CharField(max_length=20, blank=True)
    recurso = models.CharField(max_length=200)
    acao = models.CharField(max_length=100)
    instante = models.DateTimeField(auto_now_add=True, db_index=True)
    resultado = models.CharField(max_length=10)  # ok, falha, negado
    correlacao = models.CharField(max_length=32)
    ip = models.GenericIPAddressField(null=True, blank=True)
    detalhe = models.CharField(max_length=200, blank=True)

    objects = EventoQuerySet.as_manager()

    class Meta:
        ordering = ["-id"]

    def save(self, *a, **k):
        if not self._state.adding:
            raise PermissionError("Auditoria e imutavel")
        super().save(*a, **k)

    def delete(self, *a, **k):
        raise PermissionError("Auditoria e imutavel")


import uuid


class Tarefa(models.Model):
    """Operacao administrativa acompanhada por identificador."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    usuario = models.CharField(max_length=150)
    perfil = models.CharField(max_length=20)
    servico = models.CharField(max_length=30)
    acao = models.CharField(max_length=10)
    estado = models.CharField(max_length=15, default="solicitada")
    criada = models.DateTimeField(auto_now_add=True)
    finalizada = models.DateTimeField(null=True, blank=True)
    detalhe = models.CharField(max_length=200, blank=True)
    correlacao = models.CharField(max_length=32)

    class Meta:
        ordering = ["-criada"]


class ConfigVersao(models.Model):
    """Historico de alteracoes de configuracao (valor anterior, novo e versao salva)."""
    servico = models.CharField(max_length=30)
    parametro = models.CharField(max_length=50)
    valor_anterior = models.CharField(max_length=30)
    valor_novo = models.CharField(max_length=30)
    versao = models.CharField(max_length=14)
    usuario = models.CharField(max_length=150)
    instante = models.DateTimeField(auto_now_add=True)
    restaurada = models.BooleanField(default=False)

    class Meta:
        ordering = ["-id"]


class DnsVersao(models.Model):
    """Historico de alteracoes na zona DNS para auditoria e restauracao."""
    acao = models.CharField(max_length=20)
    descricao = models.CharField(max_length=150)
    versao = models.CharField(max_length=14)
    usuario = models.CharField(max_length=150)
    instante = models.DateTimeField(auto_now_add=True)
    restaurada = models.BooleanField(default=False)

    class Meta:
        ordering = ["-id"]
