from django import forms
from django.utils import timezone

from .models import AnexoProntuario, Prontuario
from .arquivos import validar_arquivo


class ProntuarioForm(forms.ModelForm):
    motivo_alteracao = forms.CharField(
        label='Motivo da alteração', required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control', 'rows': 3,
            'placeholder': 'Explique por que este registro precisa ser alterado.',
        }),
    )
    class Meta:
        model = Prontuario
        fields = [
            'tipo_consulta', 'data_consulta', 'hora_consulta',
            'queixa_principal', 'evolucao', 'evolucao_fisica', 'evolucao_cognitiva', 'evolucao_comportamental', 'conduta',
            'proxima_consulta', 'observacoes'
        ]
        widgets = {
            'tipo_consulta': forms.Select(attrs={'class': 'form-select'}),
            'data_consulta': forms.DateInput(
                attrs={'class': 'form-control', 'type': 'date'}, format='%Y-%m-%d'
            ),
            'hora_consulta': forms.TimeInput(
                attrs={'class': 'form-control', 'type': 'time'}
            ),
            'queixa_principal': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'evolucao_fisica': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'evolucao_cognitiva': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'evolucao_comportamental': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'evolucao': forms.Textarea(attrs={'class': 'form-control', 'rows': 6,
                                              'placeholder': 'Descreva a evolução do paciente nesta consulta...'}),
            'conduta': forms.Textarea(attrs={'class': 'form-control', 'rows': 4,
                                             'placeholder': 'Plano terapêutico, orientações, encaminhamentos...'}),
            'proxima_consulta': forms.DateInput(
                attrs={'class': 'form-control', 'type': 'date'}, format='%Y-%m-%d'
            ),
            'observacoes': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        hoje = timezone.localdate().strftime('%Y-%m-%d')
        # Limita o campo data_consulta no navegador até a data de hoje
        self.fields['data_consulta'].widget.attrs['max'] = hoje
        # Sugere a data de hoje por padrão se for novo registro
        if not self.instance or not self.instance.pk:
            self.initial['data_consulta'] = hoje

        if self.instance and self.instance.pk:
            if self.instance.data_consulta:
                self.initial['data_consulta'] = self.instance.data_consulta
            if self.instance.proxima_consulta:
                self.initial['proxima_consulta'] = self.instance.proxima_consulta

    def clean_data_consulta(self):
        data = self.cleaned_data.get('data_consulta')
        if data and data > timezone.localdate():
            raise forms.ValidationError('A data da consulta não pode ser no futuro. Para agendamento, utilize o campo "Próxima Consulta".')
        return data

    def clean(self):
        cleaned_data = super().clean()
        data_consulta = cleaned_data.get('data_consulta')
        proxima = cleaned_data.get('proxima_consulta')
        if data_consulta and proxima and proxima < data_consulta:
            self.add_error('proxima_consulta', 'A data da próxima consulta não pode ser anterior à data do atendimento.')
        if self.instance and self.instance.pk and self.campos_alterados:
            motivo = (cleaned_data.get('motivo_alteracao') or '').strip()
            if not motivo:
                self.add_error('motivo_alteracao', 'Informe o motivo da alteração para preservar a auditoria.')
        return cleaned_data

    @property
    def campos_alterados(self):
        return [campo for campo in self.changed_data if campo != 'motivo_alteracao']


class RestaurarVersaoForm(forms.Form):
    motivo = forms.CharField(
        label='Motivo da restauração', required=True,
        widget=forms.Textarea(attrs={
            'class': 'form-control', 'rows': 3,
            'placeholder': 'Explique por que você está voltando para esta versão.',
        }),
    )


class AnexoProntuarioForm(forms.ModelForm):
    motivo = forms.CharField(
        label='Motivo', required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Motivo (opcional)'}),
    )

    class Meta:
        model = AnexoProntuario
        fields = ['arquivo']
        widgets = {
            'arquivo': forms.ClearableFileInput(attrs={
                'class': 'form-control',
                'accept': '.pdf,.png,.jpg,.jpeg,.webp,.docx,.odt',
            }),
        }

    def clean_arquivo(self):
        arquivo = self.cleaned_data['arquivo']
        self.content_type = validar_arquivo(arquivo)
        return arquivo
