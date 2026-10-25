from django.core.exceptions import ValidationError
from django.db import models

from .documentos import documento_valido, normalizar_documento


class Parceiro(models.Model):
    TIPO_CHOICES = [
        ('empresa', 'Empresa'),
        ('instituto', 'Instituto'),
        ('pessoa', 'Pessoa'),
        ('governo', 'Governo'),
        ('outro', 'Outro'),
    ]

    nome = models.CharField(max_length=200, verbose_name='Nome')
    tipo = models.CharField(max_length=20, choices=TIPO_CHOICES, default='empresa', verbose_name='Tipo')
    documento = models.CharField(
        max_length=18, blank=True, null=True, unique=True, verbose_name='CPF/CNPJ',
    )
    contato_responsavel = models.CharField(
        max_length=200, blank=True, verbose_name='Contato responsável',
    )
    telefone = models.CharField(max_length=20, blank=True, verbose_name='Telefone')
    email = models.EmailField(blank=True, verbose_name='E-mail')
    endereco = models.TextField(blank=True, verbose_name='Endereço')
    site = models.URLField(blank=True, verbose_name='Site')
    como_ajudou = models.TextField(blank=True, verbose_name='Como o parceiro ajuda')
    ativo = models.BooleanField(default=True, verbose_name='Ativo')
    observacoes = models.TextField(blank=True, verbose_name='Observações')
    criado_em = models.DateTimeField(auto_now_add=True, verbose_name='Criado em')
    atualizado_em = models.DateTimeField(auto_now=True, verbose_name='Atualizado em')

    class Meta:
        verbose_name = 'Parceiro'
        verbose_name_plural = 'Parceiros'
        ordering = ['nome']

    def __str__(self):
        return self.nome

    def clean(self):
        super().clean()
        if self.documento and not documento_valido(self.documento):
            raise ValidationError({
                'documento': 'Informe um CPF ou CNPJ válido.',
            })

    def save(self, *args, **kwargs):
        if self.documento:
            self.documento = normalizar_documento(self.documento) or self.documento
        else:
            self.documento = None
        super().save(*args, **kwargs)
