from django.contrib.auth.models import AbstractUser
from django.db import models


class Usuario(AbstractUser):
    PERFIL_CHOICES = [
        ('master', 'Master'),
        ('admin', 'Administrador'),
        ('profissional', 'Profissional de Saúde'),
        ('recepcionista', 'Recepcionista'),
    ]

    ESPECIALIDADE_CHOICES = [
        ('', 'Não se aplica'),
        ('fonoaudiologo', 'Fonoaudiólogo(a)'),
        ('fisioterapeuta', 'Fisioterapeuta'),
        ('psicologo', 'Psicólogo(a)'),
        ('terapeuta_ocupacional', 'Terapeuta Ocupacional'),
        ('medico', 'Médico(a)'),
        ('nutricionista', 'Nutricionista'),
        ('pedagogo', 'Pedagogo(a)'),
        ('assistente_social', 'Assistente Social'),
        ('outro', 'Outro'),
    ]

    perfil = models.CharField(
        max_length=20,
        choices=PERFIL_CHOICES,
        default='recepcionista',
        verbose_name='Perfil'
    )
    especialidade = models.CharField(
        max_length=50,
        choices=ESPECIALIDADE_CHOICES,
        blank=True,
        default='',
        verbose_name='Especialidade'
    )
    registro_profissional = models.CharField(
        max_length=30,
        blank=True,
        verbose_name='Registro Profissional (CRM/CRFa/CRP...)'
    )
    telefone = models.CharField(max_length=20, verbose_name='Telefone')
    ativo = models.BooleanField(default=True, verbose_name='Ativo')
    deve_trocar_senha = models.BooleanField(default=False, verbose_name='Deve trocar a senha')
    senha_alterada_em = models.DateTimeField(null=True, blank=True, verbose_name='Senha alterada em')

    class Meta:
        verbose_name = 'Usuário'
        verbose_name_plural = 'Usuários'
        ordering = ['first_name', 'last_name']

    def save(self, *args, **kwargs):
        # ``ativo`` é o campo canônico da aplicação. ``is_active`` é apenas o
        # espelho exigido pelo Django para autenticação e pelo admin; mantê-los
        # iguais evita que uma conta desativada continue entrando pelo admin.
        self.is_active = self.ativo
        update_fields = kwargs.get('update_fields')
        if update_fields is not None:
            update_fields = list(update_fields)
            if 'ativo' in update_fields and 'is_active' not in update_fields:
                update_fields.append('is_active')
            kwargs['update_fields'] = update_fields
        super().save(*args, **kwargs)

    def __str__(self):
        nome = self.get_full_name() or self.username
        return f"{nome} ({self.get_perfil_display()})"

    @property
    def nome_completo(self):
        return self.get_full_name() or self.username

    def is_admin(self):
        return self.perfil in ('master', 'admin') or self.is_superuser

    def is_master(self):
        return self.perfil == 'master' or self.is_superuser

    def is_profissional(self):
        return self.perfil == 'profissional'

    def is_recepcionista(self):
        return self.perfil == 'recepcionista'

    def pode_cadastrar_pacientes(self):
        return self.is_admin() or self.is_recepcionista()

    def pode_analisar_vinculos(self):
        return self.is_admin() or self.is_recepcionista()

    def pode_gerenciar_parceiros(self):
        return self.is_admin() or self.is_recepcionista()

    def pode_acessar_financeiro(self):
        return self.is_admin() or self.is_recepcionista()

    def pode_gerenciar_financeiro(self):
        return self.is_admin() or self.is_recepcionista()

    def pode_gerar_relatorios(self):
        # Política intencional: a recepção pode ver conteúdo clínico em
        # relatórios, mas não pode criar, editar ou excluir prontuários.
        return self.is_admin() or self.is_profissional() or self.is_recepcionista()


class TentativaAcesso(models.Model):
    ESCOPO_USUARIO = 'usuario'
    ESCOPO_IP = 'ip'
    ESCOPO_CHOICES = [
        (ESCOPO_USUARIO, 'Usuário'),
        (ESCOPO_IP, 'IP'),
    ]

    escopo = models.CharField(max_length=10, choices=ESCOPO_CHOICES, verbose_name='Escopo')
    identificador = models.CharField(max_length=150, verbose_name='Identificador')
    falhas = models.PositiveIntegerField(default=0, verbose_name='Falhas')
    bloqueado_ate = models.DateTimeField(null=True, blank=True, verbose_name='Bloqueado até')
    ultima_falha = models.DateTimeField(null=True, blank=True, verbose_name='Última falha')
    criado_em = models.DateTimeField(auto_now_add=True, verbose_name='Criado em')

    class Meta:
        verbose_name = 'Tentativa de acesso'
        verbose_name_plural = 'Tentativas de acesso'
        ordering = ['-ultima_falha', '-pk']
        constraints = [
            models.UniqueConstraint(
                fields=['escopo', 'identificador'],
                name='uniq_tentativa_escopo_identificador',
            ),
        ]
        indexes = [
            models.Index(fields=['bloqueado_ate'], name='tentativa_bloqueado_idx'),
        ]

    def __str__(self):
        return f'{self.get_escopo_display()} — {self.identificador} ({self.falhas})'
