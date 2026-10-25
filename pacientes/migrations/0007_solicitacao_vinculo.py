from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('pacientes', '0006_alter_paciente_cpf'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='SolicitacaoVinculo',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('status', models.CharField(choices=[('pendente', 'Pendente'), ('aprovada', 'Aprovada'), ('recusada', 'Recusada')], default='pendente', max_length=10)),
                ('solicitado_em', models.DateTimeField(auto_now_add=True, verbose_name='Solicitado em')),
                ('decidido_em', models.DateTimeField(blank=True, null=True, verbose_name='Decidido em')),
                ('decidido_por', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='solicitacoes_vinculo_decididas', to=settings.AUTH_USER_MODEL, verbose_name='Decidido por')),
                ('paciente', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='solicitacoes_vinculo', to='pacientes.paciente', verbose_name='Paciente')),
                ('profissional', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='solicitacoes_vinculo', to=settings.AUTH_USER_MODEL, verbose_name='Profissional')),
            ],
            options={
                'verbose_name': 'Solicitação de vínculo',
                'verbose_name_plural': 'Solicitações de vínculo',
                'ordering': ['solicitado_em'],
            },
        ),
        migrations.AddConstraint(
            model_name='solicitacaovinculo',
            constraint=models.UniqueConstraint(condition=models.Q(('status', 'pendente')), fields=('paciente', 'profissional'), name='unique_pending_patient_professional_link'),
        ),
    ]
