from django.db import migrations


def criar(apps, schema_editor):
    Imagem = apps.get_model("laboratorio", "Imagem")
    Perfil = apps.get_model("laboratorio", "Perfil")
    Capacidade = apps.get_model("laboratorio", "Capacidade")
    Imagem.objects.get_or_create(codigo="debian13-xfce", defaults=dict(
        nome="Debian 13 Desktop", versao="v1", vm_base="BASE-LINUX-v1", snapshot="v1",
        sistema="Debian 13 (netinst) + XFCE 4 + xrdp",
        aplicacoes="Terminal, editor Mousepad, gerenciador de arquivos Thunar"))
    # Host de 3,7 GiB RAM / 8 threads: perfis pequenos e 1 instancia ativa (ver docs/laboratorio)
    Perfil.objects.get_or_create(codigo="basico", defaults=dict(nome="Básico", cpus=1, memoria_mb=768))
    Perfil.objects.get_or_create(codigo="duplo", defaults=dict(nome="Duplo", cpus=2, memoria_mb=1024))
    Capacidade.objects.get_or_create(pk=1, defaults=dict(
        max_ativas=1, cpus_reservaveis=2, memoria_reservavel_mb=1024, max_registradas=3))


class Migration(migrations.Migration):
    dependencies = [("laboratorio", "0001_initial")]
    operations = [migrations.RunPython(criar, migrations.RunPython.noop)]
