# Generated manually for the audit trail introduced after 0004.

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('prontuarios', '0004_prontuario_evolucao_cognitiva_and_more'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='VersaoProntuario',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('acao', models.CharField(choices=[('criacao', 'Criação'), ('edicao', 'Edição')], max_length=10)),
                ('motivo', models.TextField(blank=True, verbose_name='Motivo da alteração')),
                ('dados_anteriores', models.JSONField(default=dict, editable=False)),
                ('dados_novos', models.JSONField(default=dict, editable=False)),
                ('criado_em', models.DateTimeField(auto_now_add=True)),
                ('alterado_por', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='versoes_prontuario', to=settings.AUTH_USER_MODEL, verbose_name='Alterado por')),
                ('prontuario', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='versoes', to='prontuarios.prontuario', verbose_name='Prontuário')),
            ],
            options={
                'verbose_name': 'Versão de prontuário',
                'verbose_name_plural': 'Versões de prontuários',
                'ordering': ['-criado_em', '-pk'],
            },
        ),
    ]
