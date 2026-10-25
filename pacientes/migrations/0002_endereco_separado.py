from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('pacientes', '0001_initial')]

    operations = [
        migrations.AddField(model_name='paciente', name=name,
            field=models.CharField(blank=True, default='', max_length=length, verbose_name=label),
            preserve_default=False)
        for name, length, label in [
            ('rua', 200, 'Rua'), ('numero', 20, 'Número'),
            ('bairro', 100, 'Bairro'), ('cidade', 100, 'Cidade'), ('estado', 2, 'Estado'),
        ]
    ]
