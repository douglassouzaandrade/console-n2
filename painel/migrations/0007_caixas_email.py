"""Caixas de e-mail de teste atribuidas por grupo (caixa_aluno, caixa_suporte).

Ser administrador nao da acesso automatico: cada usuario recebe as caixas explicitamente.
Atribuicao inicial do laboratorio: operador1 -> aluno e suporte; leitor1 -> suporte (so leitura,
pelo perfil); douglas (administrador) -> suporte. Muda-se no admin do Django.
"""
from django.db import migrations

INICIAL = {"operador1": ["aluno", "suporte"], "leitor1": ["suporte"], "douglas": ["suporte"]}


def criar(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    User = apps.get_model("auth", "User")
    grupos = {c: Group.objects.get_or_create(name=f"caixa_{c}")[0] for c in ("aluno", "suporte")}
    for nome, caixas in INICIAL.items():
        u = User.objects.filter(username=nome).first()
        if u:
            for c in caixas:
                u.groups.add(grupos[c])


def desfazer(apps, schema_editor):
    apps.get_model("auth", "Group").objects.filter(name__in=["caixa_aluno", "caixa_suporte"]).delete()


class Migration(migrations.Migration):
    dependencies = [("painel", "0006_dnsversao"), ("auth", "0012_alter_user_first_name_max_length")]
    operations = [migrations.RunPython(criar, desfazer)]
