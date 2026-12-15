from django.conf import settings
from django.db import models

from core.models import RegistroImutavelManager
from pacientes.models import Paciente

from .arquivos import PrivateFileStorage, caminho_anexo


class Prontuario(models.Model):
    objects = RegistroImutavelManager()

    TIPO_CONSULTA_CHOICES = [
        ('avaliacao', 'Avaliação Inicial'),
        ('retorno', 'Retorno'),
        ('terapia', 'Sessão de Terapia'),
        ('consulta', 'Consulta'),
        ('outro', 'Outro'),
    ]

    paciente = models.ForeignKey(
        Paciente,
        on_delete=models.PROTECT,
        related_name='prontuarios',
        verbose_name='Paciente'
    )
    profissional = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='prontuarios',
        verbose_name='Profissional'
    )
    tipo_consulta = models.CharField(
        max_length=20,
        choices=TIPO_CONSULTA_CHOICES,
        default='retorno',
        verbose_name='Tipo de Consulta'
    )
    data_consulta = models.DateField(verbose_name='Data da Consulta')
    hora_consulta = models.TimeField(blank=True, null=True, verbose_name='Hora da Consulta')

    # Conteúdo clínico
    queixa_principal = models.TextField(
        blank=True,
        verbose_name='Queixa Principal / Motivo da Consulta'
    )
    evolucao = models.TextField(verbose_name='Evolução Geral / Registro Clínico')
    evolucao_fisica = models.TextField(blank=True, verbose_name='Evolução Física')
    evolucao_cognitiva = models.TextField(blank=True, verbose_name='Evolução Cognitiva')
    evolucao_comportamental = models.TextField(blank=True, verbose_name='Evolução Comportamental')
    conduta = models.TextField(blank=True, verbose_name='Conduta / Plano Terapêutico')
    proxima_consulta = models.DateField(blank=True, null=True, verbose_name='Próxima Consulta')
    observacoes = models.TextField(blank=True, verbose_name='Observações')

    # Controle
    data_criacao = models.DateTimeField(auto_now_add=True)
    data_atualizacao = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Prontuário'
        verbose_name_plural = 'Prontuários'
        ordering = ['-data_consulta', '-data_criacao']

    def __str__(self):
        return f"Prontuário de {self.paciente.nome} - {self.data_consulta} ({self.profissional.nome_completo})"

    def delete(self, *args, **kwargs):
        raise ValueError('Prontuários não podem ser excluídos; use o fluxo auditado.')


class AnexoProntuario(models.Model):
    prontuario = models.ForeignKey(
        Prontuario, on_delete=models.PROTECT, related_name='anexos',
        verbose_name='Prontuário',
    )
    arquivo = models.FileField(
        upload_to=caminho_anexo, storage=PrivateFileStorage, max_length=255,
        verbose_name='Arquivo',
    )
    nome_original = models.CharField(max_length=255, verbose_name='Nome original')
    content_type = models.CharField(max_length=100, verbose_name='Tipo de conteúdo')
    tamanho = models.PositiveBigIntegerField(verbose_name='Tamanho')
    hash_sha256 = models.CharField(max_length=64, blank=True, verbose_name='Hash SHA-256')
    enviado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name='anexos_enviados', verbose_name='Enviado por',
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    ativo = models.BooleanField(default=True, verbose_name='Ativo')
    removido_em = models.DateTimeField(null=True, blank=True, verbose_name='Removido em')
    removido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name='anexos_removidos', verbose_name='Removido por',
    )

    class Meta:
        verbose_name = 'Anexo de prontuário'
        verbose_name_plural = 'Anexos de prontuários'
        ordering = ['-criado_em', '-pk']

    def __str__(self):
        return self.nome_original


class VersaoProntuario(models.Model):
    """Registro imutável das alterações realizadas pelo fluxo clínico."""

    objects = RegistroImutavelManager()

    ACAO_CRIACAO = 'criacao'
    ACAO_EDICAO = 'edicao'
    ACAO_ANEXO_ADICIONADO = 'anexo_adicionado'
    ACAO_ANEXO_REMOVIDO = 'anexo_removido'
    ACAO_RESTAURACAO = 'restauracao'
    ACAO_CHOICES = [
        (ACAO_CRIACAO, 'Criação'),
        (ACAO_EDICAO, 'Edição'),
        (ACAO_ANEXO_ADICIONADO, 'Anexo adicionado'),
        (ACAO_ANEXO_REMOVIDO, 'Anexo removido'),
        (ACAO_RESTAURACAO, 'Restauração'),
    ]

    prontuario = models.ForeignKey(
        Prontuario, on_delete=models.PROTECT, related_name='versoes',
        verbose_name='Prontuário',
    )
    acao = models.CharField(max_length=20, choices=ACAO_CHOICES)
    alterado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name='versoes_prontuario', verbose_name='Alterado por',
    )
    motivo = models.TextField(blank=True, verbose_name='Motivo da alteração')
    dados_anteriores = models.JSONField(default=dict, editable=False)
    dados_novos = models.JSONField(default=dict, editable=False)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Versão de prontuário'
        verbose_name_plural = 'Versões de prontuários'
        ordering = ['-criado_em', '-pk']

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError('Versões de prontuário são imutáveis.')
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError('Versões de prontuário não podem ser excluídas.')
