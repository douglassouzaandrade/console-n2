from django.db import migrations


def atualizar(apps, schema_editor):
    # A base passou a ser um clone generalizado do Lubuntu 25.04 do laboratorio:
    # a rede do host baixava a ISO do Debian a ~64 KB/s (estimativa de 3 h).
    Imagem = apps.get_model("laboratorio", "Imagem")
    Imagem.objects.filter(codigo="debian13-xfce").update(
        codigo="lubuntu2504-lxqt", nome="Lubuntu 25.04 Desktop",
        sistema="Lubuntu 25.04 (Ubuntu) + LXQt + xrdp",
        aplicacoes="Terminal QTerminal, editor FeatherPad, arquivos PCManFM-Qt, Firefox")


class Migration(migrations.Migration):
    dependencies = [("laboratorio", "0002_catalogo_inicial")]
    operations = [migrations.RunPython(atualizar, migrations.RunPython.noop)]
