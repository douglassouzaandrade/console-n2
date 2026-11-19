from django.db import models


class EstadoSistema(models.Model):
    """Pares chave/valor da aplicacao (ex.: hostname original)."""
    chave = models.CharField(max_length=50, unique=True)
    valor = models.CharField(max_length=100)
    atualizado_em = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.chave}={self.valor}"
