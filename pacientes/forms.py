from django import forms
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from django.utils import timezone

from core.texto import normalizar_telefone

from .arquivos import validar_foto
from .models import Paciente


class ValidacoesPacienteMixin:
    """Validações compartilhadas entre o formulário da aplicação e o admin."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        foto = getattr(self.instance, 'foto', None)
        self._foto_original = foto.name if foto else ''

    def clean_data_nascimento(self):
        data = self.cleaned_data.get('data_nascimento')
        if data and data > timezone.localdate():
            raise forms.ValidationError('A data de nascimento não pode ser uma data futura.')
        return data

    def clean_cpf(self):
        import re
        cpf = (self.cleaned_data.get('cpf') or '').strip()
        if not cpf:
            return None
        if not re.fullmatch(r'(?:[0-9]{11}|[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2})', cpf):
            raise forms.ValidationError('Informe um CPF com 11 números.')
        numeros = re.sub(r'\D', '', cpf)
        if len(set(numeros)) == 1:
            raise forms.ValidationError('CPF inválido. Confira os números informados.')
        for tamanho in (9, 10):
            soma = sum(int(numeros[i]) * (tamanho + 1 - i) for i in range(tamanho))
            resto = soma % 11
            digito = 0 if resto < 2 else 11 - resto
            if int(numeros[tamanho]) != digito:
                raise forms.ValidationError('CPF inválido. Confira os números informados.')
        return f'{numeros[:3]}.{numeros[3:6]}.{numeros[6:9]}-{numeros[9:]}'

    def clean_telefone(self):
        telefone = normalizar_telefone(self.cleaned_data.get('telefone'))
        if not telefone:
            raise forms.ValidationError('Informe um telefone com DDD (10 ou 11 números).')
        return telefone

    def clean_telefone_responsavel(self):
        telefone = normalizar_telefone(self.cleaned_data.get('telefone_responsavel'))
        if not telefone:
            raise forms.ValidationError('Informe um telefone com DDD (10 ou 11 números).')
        return telefone


class PacienteForm(ValidacoesPacienteMixin, forms.ModelForm):
    estado = forms.ChoiceField(
        label='Estado', required=False,
        choices=[('', 'Selecione')] + [(uf, uf) for uf in
            'AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO'.split()],
        widget=forms.Select(attrs={'class': 'form-select', 'autocomplete': 'address-level1'}),
    )
    remover_foto = forms.BooleanField(
        label='Remover foto atual', required=False,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )

    class Meta:
        model = Paciente
        # Vínculos só podem nascer do fluxo Solicitação -> decisão administrativa.
        # Este formulário também é usado por administradores, portanto o campo não
        # pode ser exposto como atalho para alterar o M2M diretamente.
        exclude = ['data_cadastro', 'data_atualizacao', 'ativo', 'endereco', 'profissionais']
        widgets = {
            'nome': forms.TextInput(attrs={'class': 'form-control'}),
            'data_nascimento': forms.DateInput(
                attrs={'class': 'form-control', 'placeholder': 'dd/mm/aaaa', 'inputmode': 'numeric', 'maxlength': 10, 'autocomplete': 'bday'}, format='%d/%m/%Y'
            ),
            'sexo': forms.Select(attrs={'class': 'form-select'}),
            'cpf': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ex.: 000.000.000-00', 'inputmode': 'numeric', 'maxlength': 14, 'aria-describedby': 'cpf-status'}),
            'rg': forms.TextInput(attrs={'class': 'form-control'}),
            'tipo_sanguineo': forms.Select(attrs={'class': 'form-select'}),
            'foto': forms.FileInput(attrs={'class': 'photo-input', 'accept': 'image/*', 'aria-describedby': 'foto-nome'}),
            'telefone': forms.TextInput(attrs={'class': 'form-control', 'type': 'tel', 'inputmode': 'tel', 'autocomplete': 'tel-national', 'placeholder': 'Ex.: (43) 99999-9999', 'maxlength': 15}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'rua': forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'address-line1'}),
            'cep': forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'postal-code', 'inputmode': 'numeric', 'placeholder': '00000-000', 'aria-describedby': 'cep-status'}),
            'numero': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ex.: 123 ou s/n'}),
            'complemento': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ex.: apartamento 12, bloco B ou casa dos fundos', 'autocomplete': 'address-line2'}),
            'bairro': forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'address-level3'}),
            'cidade': forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'address-level2'}),
            'nome_responsavel': forms.TextInput(attrs={'class': 'form-control'}),
            'parentesco_responsavel': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Pai, Mãe, Tutor...'}),
            'telefone_responsavel': forms.TextInput(attrs={'class': 'form-control', 'type': 'tel', 'inputmode': 'tel', 'autocomplete': 'tel-national', 'placeholder': 'Ex.: (43) 99999-9999', 'maxlength': 15}),
            'email_responsavel': forms.EmailInput(attrs={'class': 'form-control'}),
            'diagnostico': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'alergias': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'medicamentos': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'observacoes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user and not user.is_admin():
            for campo in ['diagnostico', 'alergias', 'medicamentos', 'observacoes', 'tipo_sanguineo']:
                self.fields.pop(campo, None)
        self.fields['data_nascimento'].input_formats = ['%d/%m/%Y', '%Y-%m-%d']
        self.fields['data_nascimento'].error_messages['invalid'] = 'Informe uma data válida no formato dd/mm/aaaa.'
        # Garante formato correto da data no campo de edição
        if self.instance and self.instance.pk and self.instance.data_nascimento:
            self.initial['data_nascimento'] = self.instance.data_nascimento.strftime('%d/%m/%Y')

    def clean_foto(self):
        foto = self.cleaned_data.get('foto')
        if isinstance(foto, UploadedFile):
            return validar_foto(foto)
        return foto

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('remover_foto') and not self.files.get('foto'):
            if self.instance.foto:
                self._foto_removida = self.instance.foto.name
            cleaned['foto'] = False
        return cleaned

    def save(self, commit=True):
        nome_removido = getattr(self, '_foto_removida', '')
        nome_anterior = getattr(self, '_foto_original', '')
        instance = super().save(commit)
        if commit:
            storage = instance._meta.get_field('foto').storage
            if nome_removido:
                transaction.on_commit(lambda: storage.delete(nome_removido))
            elif (self.files.get('foto') and nome_anterior
                    and instance.foto.name != nome_anterior):
                transaction.on_commit(lambda: storage.delete(nome_anterior))
        return instance

    def clean_parentesco_responsavel(self):
        parentesco = ' '.join((self.cleaned_data.get('parentesco_responsavel') or '').split())
        if not parentesco:
            raise forms.ValidationError('Informe o parentesco do responsável.')
        return parentesco

    def clean_cep(self):
        import re
        cep = self.cleaned_data.get('cep', '').strip()
        if not cep:
            return ''
        if not re.fullmatch(r'\d{5}-?\d{3}', cep, flags=re.ASCII):
            raise forms.ValidationError('Informe um CEP com 8 números, como 00000-000.')
        numeros = cep.replace('-', '')
        return f'{numeros[:5]}-{numeros[5:]}'
