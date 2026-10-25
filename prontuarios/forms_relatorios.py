from django import forms

from pacientes.permissoes import pacientes_visiveis
from usuarios.models import Usuario
from .models import Prontuario


class FiltroRelatorio(forms.Form):
    paciente = forms.ModelChoiceField(
        queryset=None,
        required=True,
        empty_label='Selecione um paciente',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    profissional = forms.ModelMultipleChoiceField(
        queryset=None,
        required=False,
        label='Profissionais',
        widget=forms.SelectMultiple(attrs={'class': 'form-select', 'size': 6}),
    )
    inicio = forms.DateField(
        required=False, label='Data inicial',
        widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
    )
    fim = forms.DateField(
        required=False, label='Data final',
        widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
    )
    formato = forms.ChoiceField(
        choices=[('pdf', 'PDF'), ('docx', 'Word (DOCX)')],
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        visiveis = pacientes_visiveis(user)
        self.fields['paciente'].queryset = (
            visiveis.filter(prontuarios__isnull=False).distinct().order_by('nome')
        )
        profissionais = Usuario.objects.filter(
            perfil='profissional', ativo=True, is_active=True, prontuarios__paciente__in=visiveis,
        )
        paciente_id = self.data.get('paciente') if self.is_bound else None
        if paciente_id and str(paciente_id).isdigit():
            profissionais = profissionais.filter(prontuarios__paciente_id=paciente_id)
        self.fields['profissional'].queryset = profissionais.distinct().order_by(
            'first_name', 'last_name', 'username',
        )

    def clean(self):
        dados = super().clean()
        if dados.get('inicio') and dados.get('fim') and dados['inicio'] > dados['fim']:
            self.add_error('fim', 'A data final deve ser igual ou posterior à inicial.')
        paciente = dados.get('paciente')
        profissionais = dados.get('profissional')
        if paciente and profissionais:
            com_registros = set(
                Prontuario.objects.filter(
                    paciente=paciente, profissional__in=profissionais,
                ).values_list('profissional_id', flat=True)
            )
            if any(profissional.pk not in com_registros for profissional in profissionais):
                self.add_error(
                    'profissional',
                    'Selecione apenas profissionais com registros para este paciente.',
                )
        return dados
