from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("painel", "0002_evento")]
    operations = [
        migrations.RunSQL(
            "CREATE TRIGGER evento_sem_update BEFORE UPDATE ON painel_evento "
            "BEGIN SELECT RAISE(ABORT, 'auditoria imutavel'); END;",
            "DROP TRIGGER evento_sem_update;"),
        migrations.RunSQL(
            "CREATE TRIGGER evento_sem_delete BEFORE DELETE ON painel_evento "
            "BEGIN SELECT RAISE(ABORT, 'auditoria imutavel'); END;",
            "DROP TRIGGER evento_sem_delete;"),
    ]
