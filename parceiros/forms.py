import re

from django import forms

from core.texto import normalizar_telefone

from .documentos import normalizar_documento
from .models import Parceiro


class ParceiroForm(forms.ModelForm):
    class Meta:
        model = Parceiro
        fields = [
            'nome', 'tipo', 'documento', 'contato_responsavel', 'telefone',
            'email', 'endereco', 'site', 'como_ajudou', 'observacoes',
        ]
        widgets = {
            'nome': forms.TextInput(attrs={'class': 'form-control'}),
            'tipo': forms.Select(attrs={'class': 'form-select'}),
            'documento': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'CPF ou CNPJ'}),
            'contato_responsavel': forms.TextInput(attrs={'class': 'form-control'}),
            'telefone': forms.TextInput(attrs={'class': 'form-control', 'type': 'tel'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'endereco': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'site': forms.URLInput(attrs={'class': 'form-control'}),
            'como_ajudou': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'observacoes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }

    def clean_documento(self):
        documento = (self.cleaned_data.get('documento') or '').strip()
        if not documento:
            return None
        numeros = re.sub(r'\D', '', documento)
        if len(numeros) not in (11, 14):
            raise forms.ValidationError('Informe um CPF (11 números) ou CNPJ (14 números).')
        documento = normalizar_documento(numeros)
        if not documento:
            if len(numeros) == 11:
                raise forms.ValidationError('CPF inválido. Confira os números informados.')
            raise forms.ValidationError('CNPJ inválido. Confira os números informados.')

        existentes = Parceiro.objects.filter(documento__in=[documento, numeros])
        if self.instance.pk:
            existentes = existentes.exclude(pk=self.instance.pk)
        if existentes.exists():
            raise forms.ValidationError('Já existe um parceiro cadastrado com este documento.')
        return documento

    def clean_telefone(self):
        telefone = (self.cleaned_data.get('telefone') or '').strip()
        if not telefone:
            return ''
        digitos = re.sub(r'\D', '', telefone)
        if len(digitos) not in (10, 11):
            raise forms.ValidationError('Informe um telefone com DDD (10 ou 11 números).')
        return normalizar_telefone(digitos)
