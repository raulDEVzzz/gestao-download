from datetime import date, timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

from prontuarios.arquivos import PrivateFileStorage

from .arquivos import caminho_foto


def data_aniversario_no_ano(nascimento, ano):
    """Data do aniversário no ano informado.

    Política P-05: quem nasceu em 29/02 comemora em 28/02 nos anos não
    bissextos. A mesma regra é usada por ``idade``, ``aniversario_hoje``,
    ``aniversario_esta_semana`` e pelo filtro de aniversariantes.
    """
    if nascimento.month == 2 and nascimento.day == 29:
        if ano % 4 == 0 and (ano % 100 != 0 or ano % 400 == 0):
            return date(ano, 2, 29)
        return date(ano, 2, 28)
    return nascimento.replace(year=ano)


class Paciente(models.Model):
    SEXO_CHOICES = [
        ('M', 'Masculino'),
        ('F', 'Feminino'),
        ('O', 'Outro'),
    ]

    TIPO_SANGUINEO_CHOICES = [
        ('', 'Não informado'),
        ('A+', 'A+'), ('A-', 'A-'),
        ('B+', 'B+'), ('B-', 'B-'),
        ('AB+', 'AB+'), ('AB-', 'AB-'),
        ('O+', 'O+'), ('O-', 'O-'),
    ]

    # Dados pessoais
    nome = models.CharField(max_length=200, verbose_name='Nome Completo')
    data_nascimento = models.DateField(verbose_name='Data de Nascimento')
    sexo = models.CharField(max_length=1, choices=SEXO_CHOICES, verbose_name='Sexo')
    cpf = models.CharField(max_length=14, blank=True, null=True, unique=True, verbose_name='CPF')
    rg = models.CharField(max_length=20, blank=True, verbose_name='RG')
    tipo_sanguineo = models.CharField(
        max_length=5, choices=TIPO_SANGUINEO_CHOICES, blank=True, verbose_name='Tipo Sanguíneo'
    )
    foto = models.ImageField(
        upload_to=caminho_foto, storage=PrivateFileStorage(),
        blank=True, null=True, verbose_name='Foto',
    )

    # Contato
    telefone = models.CharField(max_length=20, verbose_name='Telefone')
    email = models.EmailField(blank=True, verbose_name='E-mail')
    endereco = models.TextField(blank=True, verbose_name='Endereço')
    rua = models.CharField(max_length=200, blank=True, verbose_name='Rua')
    cep = models.CharField(max_length=9, blank=True, verbose_name='CEP')
    numero = models.CharField(max_length=20, blank=True, verbose_name='Número')
    complemento = models.CharField(max_length=150, blank=True, verbose_name='Complemento')
    bairro = models.CharField(max_length=100, blank=True, verbose_name='Bairro')
    cidade = models.CharField(max_length=100, blank=True, verbose_name='Cidade')
    estado = models.CharField(max_length=2, blank=True, verbose_name='Estado')
    profissionais = models.ManyToManyField(
        settings.AUTH_USER_MODEL, blank=True, related_name='pacientes_acompanhados',
        limit_choices_to={'perfil': 'profissional', 'ativo': True, 'is_active': True},
        verbose_name='Profissionais autorizados',
    )

    # Dados do responsável
    nome_responsavel = models.CharField(max_length=200, verbose_name='Nome do Responsável')
    parentesco_responsavel = models.CharField(max_length=50, verbose_name='Parentesco')
    telefone_responsavel = models.CharField(max_length=20, verbose_name='Telefone do Responsável')
    email_responsavel = models.EmailField(blank=True, verbose_name='E-mail do Responsável')

    # Dados de saúde
    diagnostico = models.TextField(
        blank=True,
        verbose_name='Diagnóstico / Condição',
        help_text='Informe o diagnóstico principal e condições associadas'
    )
    alergias = models.TextField(blank=True, verbose_name='Alergias')
    medicamentos = models.TextField(blank=True, verbose_name='Medicamentos em uso')
    observacoes = models.TextField(blank=True, verbose_name='Observações Gerais')

    # Controle
    data_cadastro = models.DateTimeField(auto_now_add=True, verbose_name='Data de Cadastro')
    data_atualizacao = models.DateTimeField(auto_now=True, verbose_name='Última Atualização')
    ativo = models.BooleanField(default=True, verbose_name='Ativo')

    class Meta:
        verbose_name = 'Paciente'
        verbose_name_plural = 'Pacientes'
        ordering = ['nome']

    def __str__(self):
        return self.nome

    def idade(self):
        hoje = timezone.localdate()
        aniversario = data_aniversario_no_ano(self.data_nascimento, hoje.year)
        return hoje.year - self.data_nascimento.year - (hoje < aniversario)

    def aniversario_hoje(self):
        hoje = timezone.localdate()
        return data_aniversario_no_ano(self.data_nascimento, hoje.year) == hoje

    def aniversario_esta_semana(self):
        hoje = timezone.localdate()
        for i in range(7):
            dia = hoje + timedelta(days=i)
            if data_aniversario_no_ano(self.data_nascimento, dia.year) == dia:
                return True
        return False


class RegistroLembreteAniversario(models.Model):
    CANAL_WHATSAPP = 'whatsapp'
    CANAL_CHOICES = [
        (CANAL_WHATSAPP, 'WhatsApp'),
    ]

    paciente = models.ForeignKey(
        Paciente, on_delete=models.PROTECT, related_name='lembretes_aniversario',
        verbose_name='Paciente',
    )
    ano = models.PositiveSmallIntegerField(verbose_name='Ano')
    canal = models.CharField(
        max_length=20, choices=CANAL_CHOICES, default=CANAL_WHATSAPP, verbose_name='Canal',
    )
    telefone_usado = models.CharField(max_length=20, verbose_name='Telefone usado')
    enviado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name='lembretes_aniversario_enviados', verbose_name='Enviado por',
    )
    enviado_em = models.DateTimeField(auto_now_add=True, verbose_name='Enviado em')
    observacao = models.TextField(blank=True, verbose_name='Observação')

    class Meta:
        verbose_name = 'Registro de lembrete de aniversário'
        verbose_name_plural = 'Registros de lembretes de aniversário'
        ordering = ['-enviado_em', '-pk']
        constraints = [
            models.UniqueConstraint(
                fields=['paciente', 'ano', 'canal'],
                name='unique_lembrete_aniversario',
            ),
        ]

    def __str__(self):
        return f'{self.paciente} — {self.ano} ({self.get_canal_display()})'


class SolicitacaoVinculo(models.Model):
    PENDENTE = 'pendente'
    APROVADA = 'aprovada'
    RECUSADA = 'recusada'
    STATUS_CHOICES = [
        (PENDENTE, 'Pendente'),
        (APROVADA, 'Aprovada'),
        (RECUSADA, 'Recusada'),
    ]

    paciente = models.ForeignKey(
        Paciente, on_delete=models.PROTECT, related_name='solicitacoes_vinculo',
        verbose_name='Paciente',
    )
    profissional = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name='solicitacoes_vinculo', verbose_name='Profissional',
    )
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PENDENTE)
    solicitado_em = models.DateTimeField(auto_now_add=True, verbose_name='Solicitado em')
    decidido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name='solicitacoes_vinculo_decididas', verbose_name='Decidido por',
    )
    decidido_em = models.DateTimeField(null=True, blank=True, verbose_name='Decidido em')

    class Meta:
        verbose_name = 'Solicitação de vínculo'
        verbose_name_plural = 'Solicitações de vínculo'
        ordering = ['solicitado_em']
        constraints = [
            models.UniqueConstraint(
                fields=['paciente', 'profissional'],
                condition=models.Q(status='pendente'),
                name='unique_pending_patient_professional_link',
            ),
        ]

    def __str__(self):
        return f'{self.profissional} — {self.paciente} ({self.get_status_display()})'
