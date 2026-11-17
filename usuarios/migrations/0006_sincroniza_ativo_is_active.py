from django.db import migrations


def alinhar_ativo_is_active(apps, schema_editor):
    """Alinha o espelho ``is_active`` ao campo canônico ``ativo``.

    A lógica é conservadora (AND): uma conta desativada por qualquer um dos
    dois lados permanece desativada. Nunca reativa contas.
    """
    Usuario = apps.get_model('usuarios', 'Usuario')
    Usuario.objects.filter(ativo=True, is_active=False).update(ativo=False)
    Usuario.objects.filter(ativo=False, is_active=True).update(is_active=False)


class Migration(migrations.Migration):

    dependencies = [
        ('usuarios', '0005_tentativaacesso'),
    ]

    operations = [
        migrations.RunPython(
            alinhar_ativo_is_active,
            migrations.RunPython.noop,
        ),
    ]
