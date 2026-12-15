from decimal import Decimal

from django import forms

from .models import Contribuicao, Despesa, Projeto


class ValorField(forms.DecimalField):
    def to_python(self, value):
        if isinstance(value, str):
            valor = value.strip()
            if ',' in valor:
                valor = valor.replace('.', '').replace(',', '.')
            elif valor.count('.') > 1 or ('.' in valor and len(valor.rsplit('.', 1)[1]) == 3):
                valor = valor.replace('.', '')
            value = valor
        return super().to_python(value)


def _restringir_projetos_ativos(form):
    """Oferece só projetos ativos; ao editar, mantém o já vinculado."""
    projetos = Projeto.objects.filter(ativo=True)
    projeto_atual_id = getattr(form.instance, 'projeto_id', None)
    if projeto_atual_id:
        projetos = projetos | Projeto.objects.filter(pk=projeto_atual_id)
    form.fields['projeto'].queryset = projetos


def _remover_status_cancelado(form):
    """Impede definir ``cancelado`` pelo formulário; só o fluxo auditado cancela."""
    campo_status = form.fields.get('status')
    if campo_status is not None:
        campo_status.choices = [
            opcao for opcao in campo_status.choices if opcao[0] != 'cancelado'
        ]


class ProjetoForm(forms.ModelForm):
    orcamento_previsto = ValorField(
        required=False, max_digits=12, decimal_places=2, min_value=Decimal('0.00'),
        label='Orçamento previsto',
        widget=forms.TextInput(attrs={'class': 'form-control', 'inputmode': 'decimal', 'placeholder': '0,00'}),
    )

    class Meta:
        model = Projeto
        fields = [
            'nome', 'descricao', 'data_inicio', 'data_fim',
            'orcamento_previsto', 'status', 'parceiros',
        ]
        widgets = {
            'nome': forms.TextInput(attrs={'class': 'form-control'}),
            'descricao': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'data_inicio': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}, format='%Y-%m-%d'),
            'data_fim': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}, format='%Y-%m-%d'),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'parceiros': forms.SelectMultiple(attrs={'class': 'form-select', 'size': 6}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in ('data_inicio', 'data_fim'):
            self.fields[campo].input_formats = ['%Y-%m-%d', '%d/%m/%Y']


class ContribuicaoForm(forms.ModelForm):
    valor = ValorField(
        max_digits=12, decimal_places=2, min_value=Decimal('0.01'), label='Valor',
        widget=forms.TextInput(attrs={'class': 'form-control', 'inputmode': 'decimal', 'placeholder': '0,00'}),
    )

    class Meta:
        model = Contribuicao
        fields = [
            'parceiro', 'doador_nome', 'projeto', 'valor', 'data',
            'forma_pagamento', 'status', 'observacoes',
        ]
        widgets = {
            'parceiro': forms.Select(attrs={'class': 'form-select'}),
            'doador_nome': forms.TextInput(attrs={'class': 'form-control'}),
            'projeto': forms.Select(attrs={'class': 'form-select'}),
            'data': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}, format='%Y-%m-%d'),
            'forma_pagamento': forms.Select(attrs={'class': 'form-select'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'observacoes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['data'].input_formats = ['%Y-%m-%d', '%d/%m/%Y']
        _restringir_projetos_ativos(self)
        _remover_status_cancelado(self)


class DespesaForm(forms.ModelForm):
    valor = ValorField(
        max_digits=12, decimal_places=2, min_value=Decimal('0.01'), label='Valor',
        widget=forms.TextInput(attrs={'class': 'form-control', 'inputmode': 'decimal', 'placeholder': '0,00'}),
    )

    class Meta:
        model = Despesa
        fields = [
            'descricao', 'categoria', 'projeto', 'fornecedor', 'valor', 'data',
            'forma_pagamento', 'status', 'observacoes',
        ]
        widgets = {
            'descricao': forms.TextInput(attrs={'class': 'form-control'}),
            'categoria': forms.Select(attrs={'class': 'form-select'}),
            'projeto': forms.Select(attrs={'class': 'form-select'}),
            'fornecedor': forms.TextInput(attrs={'class': 'form-control'}),
            'data': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}, format='%Y-%m-%d'),
            'forma_pagamento': forms.Select(attrs={'class': 'form-select'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'observacoes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['data'].input_formats = ['%Y-%m-%d', '%d/%m/%Y']
        _restringir_projetos_ativos(self)
        _remover_status_cancelado(self)


class CancelamentoForm(forms.Form):
    motivo = forms.CharField(
        max_length=500,
        label='Justificativa',
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Descreva o motivo do cancelamento.',
        }),
        error_messages={'required': 'Informe a justificativa do cancelamento.'},
    )

    def clean_motivo(self):
        motivo = ' '.join(self.cleaned_data['motivo'].split())
        if not motivo:
            raise forms.ValidationError('Informe a justificativa do cancelamento.')
        return motivo
