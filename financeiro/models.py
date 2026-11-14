from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models

from parceiros.models import Parceiro


class Projeto(models.Model):
    STATUS_CHOICES = [
        ('planejado', 'Planejado'),
        ('ativo', 'Ativo'),
        ('encerrado', 'Encerrado'),
    ]

    nome = models.CharField(max_length=200, verbose_name='Nome')
    descricao = models.TextField(blank=True, verbose_name='Descrição')
    data_inicio = models.DateField(null=True, blank=True, verbose_name='Data de início')
    data_fim = models.DateField(null=True, blank=True, verbose_name='Data de fim')
    orcamento_previsto = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal('0.00'))], verbose_name='Orçamento previsto',
    )
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default='planejado', verbose_name='Status',
    )
    parceiros = models.ManyToManyField(
        Parceiro, blank=True, related_name='projetos', verbose_name='Parceiros',
    )
    ativo = models.BooleanField(default=True, verbose_name='Ativo')
    criado_em = models.DateTimeField(auto_now_add=True, verbose_name='Criado em')
    atualizado_em = models.DateTimeField(auto_now=True, verbose_name='Atualizado em')

    class Meta:
        verbose_name = 'Projeto'
        verbose_name_plural = 'Projetos'
        ordering = ['nome']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(orcamento_previsto__isnull=True)
                | models.Q(orcamento_previsto__gte=0),
                name='projeto_orcamento_nao_negativo',
            ),
        ]

    def __str__(self):
        return self.nome

    def clean(self):
        super().clean()
        if self.data_inicio and self.data_fim and self.data_fim < self.data_inicio:
            raise ValidationError({
                'data_fim': 'A data de fim não pode ser anterior à data de início.',
            })


class Contribuicao(models.Model):
    FORMA_PAGAMENTO_CHOICES = [
        ('pix', 'Pix'),
        ('transferencia', 'Transferência'),
        ('dinheiro', 'Dinheiro'),
        ('cartao', 'Cartão'),
        ('outro', 'Outro'),
    ]
    STATUS_CHOICES = [
        ('previsto', 'Previsto'),
        ('recebido', 'Recebido'),
        ('cancelado', 'Cancelado'),
    ]

    parceiro = models.ForeignKey(
        Parceiro, on_delete=models.PROTECT, null=True, blank=True,
        related_name='contribuicoes', verbose_name='Parceiro',
    )
    doador_nome = models.CharField(max_length=200, blank=True, verbose_name='Doador sem cadastro')
    projeto = models.ForeignKey(
        Projeto, on_delete=models.PROTECT, null=True, blank=True,
        related_name='contribuicoes', verbose_name='Projeto',
    )
    valor = models.DecimalField(
        max_digits=12, decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))], verbose_name='Valor',
    )
    data = models.DateField(verbose_name='Data')
    forma_pagamento = models.CharField(
        max_length=20, choices=FORMA_PAGAMENTO_CHOICES, default='pix', verbose_name='Forma de pagamento',
    )
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default='recebido', verbose_name='Status',
    )
    observacoes = models.TextField(blank=True, verbose_name='Observações')
    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name='contribuicoes_criadas', verbose_name='Criado por',
    )
    criado_em = models.DateTimeField(auto_now_add=True, verbose_name='Criado em')
    atualizado_em = models.DateTimeField(auto_now=True, verbose_name='Atualizado em')

    class Meta:
        verbose_name = 'Contribuição'
        verbose_name_plural = 'Contribuições'
        ordering = ['-data', '-pk']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(parceiro__isnull=False) | ~models.Q(doador_nome=''),
                name='contribuicao_com_parceiro_ou_doador',
            ),
            models.CheckConstraint(
                condition=models.Q(valor__gt=0),
                name='contribuicao_valor_positivo',
            ),
        ]
        indexes = [
            models.Index(fields=['data'], name='fin_contrib_data_idx'),
            models.Index(fields=['projeto'], name='fin_contrib_proj_idx'),
            models.Index(fields=['status'], name='fin_contrib_status_idx'),
            models.Index(fields=['parceiro'], name='fin_contrib_parc_idx'),
        ]

    def __str__(self):
        return f'{self.parceiro or self.doador_nome} — R$ {self.valor}'

    def clean(self):
        super().clean()
        if not self.parceiro_id and not (self.doador_nome or '').strip():
            raise ValidationError({
                'doador_nome': 'Informe um parceiro ou o nome do doador.',
            })


class Despesa(models.Model):
    CATEGORIA_CHOICES = [
        ('pessoal', 'Pessoal'),
        ('material', 'Material'),
        ('servicos', 'Serviços'),
        ('infraestrutura', 'Infraestrutura'),
        ('transporte', 'Transporte'),
        ('outros', 'Outros'),
    ]
    FORMA_PAGAMENTO_CHOICES = Contribuicao.FORMA_PAGAMENTO_CHOICES
    STATUS_CHOICES = [
        ('previsto', 'Previsto'),
        ('pago', 'Pago'),
        ('cancelado', 'Cancelado'),
    ]

    descricao = models.CharField(max_length=200, verbose_name='Descrição')
    categoria = models.CharField(
        max_length=20, choices=CATEGORIA_CHOICES, default='outros', verbose_name='Categoria',
    )
    projeto = models.ForeignKey(
        Projeto, on_delete=models.PROTECT, null=True, blank=True,
        related_name='despesas', verbose_name='Projeto',
    )
    fornecedor = models.CharField(max_length=200, blank=True, verbose_name='Fornecedor')
    valor = models.DecimalField(
        max_digits=12, decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))], verbose_name='Valor',
    )
    data = models.DateField(verbose_name='Data')
    forma_pagamento = models.CharField(
        max_length=20, choices=FORMA_PAGAMENTO_CHOICES, default='pix', verbose_name='Forma de pagamento',
    )
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default='pago', verbose_name='Status',
    )
    observacoes = models.TextField(blank=True, verbose_name='Observações')
    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name='despesas_criadas', verbose_name='Criado por',
    )
    criado_em = models.DateTimeField(auto_now_add=True, verbose_name='Criado em')
    atualizado_em = models.DateTimeField(auto_now=True, verbose_name='Atualizado em')

    class Meta:
        verbose_name = 'Despesa'
        verbose_name_plural = 'Despesas'
        ordering = ['-data', '-pk']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(valor__gt=0),
                name='despesa_valor_positivo',
            ),
        ]
        indexes = [
            models.Index(fields=['data'], name='fin_desp_data_idx'),
            models.Index(fields=['projeto'], name='fin_desp_proj_idx'),
            models.Index(fields=['status'], name='fin_desp_status_idx'),
        ]

    def __str__(self):
        return self.descricao
