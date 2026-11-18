from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import (
    AdminUserCreationForm,
    AuthenticationForm,
    UserChangeForm,
    UserCreationForm,
)
from django.core.exceptions import ValidationError

from core.texto import normalizar_telefone

from .models import Usuario
from .regras import campo_administrador_invalido, validar_ultimo_administrador


class LoginForm(AuthenticationForm):
    username = forms.CharField(
        label='Usuário',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Nome de usuário'})
    )
    password = forms.CharField(
        label='Senha',
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Senha'})
    )


class UsuarioCriacaoForm(UserCreationForm):
    first_name = forms.CharField(
        label='Nome',
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )
    last_name = forms.CharField(
        label='Sobrenome',
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )

    class Meta:
        model = Usuario
        fields = ['username', 'first_name', 'last_name', 'email', 'perfil',
                  'especialidade', 'registro_profissional', 'telefone', 'password1', 'password2']
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'perfil': forms.Select(attrs={'class': 'form-select', 'id': 'id_perfil'}),
            'especialidade': forms.Select(attrs={'class': 'form-select', 'id': 'id_especialidade'}),
            'registro_profissional': forms.TextInput(attrs={'class': 'form-control'}),
            'telefone': forms.TextInput(attrs={'class': 'form-control', 'type': 'tel', 'inputmode': 'tel', 'autocomplete': 'tel-national', 'placeholder': 'Ex.: (43) 99999-9999', 'maxlength': 15}),
        }

    def clean_username(self):
        username = self.cleaned_data.get('username')
        if Usuario.objects.filter(username=username).exists():
            raise forms.ValidationError('Este nome de usuário já está cadastrado. Por favor, escolha outro.')
        return username

    def clean_telefone(self):
        telefone = normalizar_telefone(self.cleaned_data.get('telefone'))
        if not telefone:
            raise forms.ValidationError('Informe um telefone com DDD (10 ou 11 números).')
        return telefone

    def clean_perfil(self):
        perfil = self.cleaned_data.get('perfil')
        if perfil == 'master' and not self._solicitante_pode_master():
            raise forms.ValidationError(
                'Apenas usuários master podem criar contas com perfil master.'
            )
        return perfil

    def _solicitante_pode_master(self):
        return bool(self.solicitante and self.solicitante.is_master())

    def __init__(self, *args, user=None, **kwargs):
        self.solicitante = user
        super().__init__(*args, **kwargs)
        self.fields['password1'].widget.attrs['class'] = 'form-control'
        self.fields['password2'].widget.attrs['class'] = 'form-control'
        if not self._solicitante_pode_master():
            self.fields['perfil'].choices = [
                opcao for opcao in self.fields['perfil'].choices
                if opcao[0] != 'master'
            ]

    def save(self, commit=True):
        usuario = super().save(commit=commit)
        usuario.deve_trocar_senha = True
        if commit:
            usuario.save(update_fields=['deve_trocar_senha'])
        return usuario


class RedefinirSenhaForm(forms.Form):
    nova_senha = forms.CharField(
        label='Senha temporária',
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'autocomplete': 'new-password'}),
    )
    confirmacao = forms.CharField(
        label='Confirme a senha temporária',
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'autocomplete': 'new-password'}),
    )

    def __init__(self, *args, usuario, **kwargs):
        self.usuario = usuario
        super().__init__(*args, **kwargs)

    def clean(self):
        dados = super().clean()
        senha = dados.get('nova_senha')
        if senha and dados.get('confirmacao') != senha:
            self.add_error('confirmacao', 'As senhas não conferem.')
        if senha:
            try:
                password_validation.validate_password(senha, self.usuario)
            except ValidationError as erro:
                self.add_error('nova_senha', erro)
        return dados


class UsuarioEdicaoForm(UserChangeForm):
    password = None  # Remove campo de senha do form de edição

    first_name = forms.CharField(
        label='Nome',
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )
    last_name = forms.CharField(
        label='Sobrenome',
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )

    class Meta:
        model = Usuario
        fields = ['username', 'first_name', 'last_name', 'email', 'perfil',
                  'especialidade', 'registro_profissional', 'telefone', 'ativo']
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'perfil': forms.Select(attrs={'class': 'form-select', 'id': 'id_perfil'}),
            'especialidade': forms.Select(attrs={'class': 'form-select', 'id': 'id_especialidade'}),
            'registro_profissional': forms.TextInput(attrs={'class': 'form-control'}),
            'telefone': forms.TextInput(attrs={'class': 'form-control', 'type': 'tel', 'inputmode': 'tel', 'autocomplete': 'tel-national', 'placeholder': 'Ex.: (43) 99999-9999', 'maxlength': 15}),
            'ativo': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, user=None, **kwargs):
        self.solicitante = user
        super().__init__(*args, **kwargs)
        if not self._solicitante_pode_master():
            self.fields['perfil'].choices = [
                opcao for opcao in self.fields['perfil'].choices
                if opcao[0] != 'master'
            ]

    def _solicitante_pode_master(self):
        return bool(self.solicitante and self.solicitante.is_master())

    def clean_telefone(self):
        telefone = normalizar_telefone(self.cleaned_data.get('telefone'))
        if not telefone:
            raise forms.ValidationError('Informe um telefone com DDD (10 ou 11 números).')
        return telefone

    def clean_perfil(self):
        perfil = self.cleaned_data.get('perfil')
        if perfil == 'master' and not self._solicitante_pode_master():
            raise forms.ValidationError(
                'Apenas usuários master podem conceder o perfil master.'
            )
        return perfil

    def clean(self):
        dados = super().clean()
        if (self.instance.pk and self.instance.is_master() and
                not self._solicitante_pode_master()):
            raise forms.ValidationError(
                'Apenas usuários master podem editar contas master ou superusuário.'
            )
        perfil = dados.get('perfil')
        ativo = dados.get('ativo')
        if perfil is not None and ativo is not None:
            try:
                validar_ultimo_administrador(
                    self.instance, perfil, ativo, ativo,
                )
            except ValidationError as erro:
                self.add_error(campo_administrador_invalido(ativo, ativo), erro)
        return dados


class UsuarioAdminCriacaoForm(AdminUserCreationForm):
    """Formulário de criação do admin, restrito a quem pode conceder master."""

    def __init__(self, *args, solicitante=None, **kwargs):
        self.solicitante = solicitante
        super().__init__(*args, **kwargs)
        if 'perfil' in self.fields and not self._solicitante_pode_master():
            self.fields['perfil'].choices = [
                opcao for opcao in self.fields['perfil'].choices
                if opcao[0] != 'master'
            ]

    def _solicitante_pode_master(self):
        return bool(self.solicitante and self.solicitante.is_master())

    def clean_perfil(self):
        perfil = self.cleaned_data.get('perfil')
        if perfil == 'master' and not self._solicitante_pode_master():
            raise forms.ValidationError(
                'Apenas usuários master podem criar contas com perfil master.'
            )
        return perfil


class UsuarioAdminForm(UserChangeForm):
    class Meta:
        model = Usuario
        fields = '__all__'
        # ``ativo`` é o único controle editável; ``is_active`` é espelho e é
        # sincronizado no ``Usuario.save()``.
        exclude = ('is_active',)

    def __init__(self, *args, solicitante=None, **kwargs):
        self.solicitante = solicitante
        super().__init__(*args, **kwargs)
        if solicitante is not None and not solicitante.is_master():
            if 'perfil' in self.fields:
                self.fields['perfil'].choices = [
                    opcao for opcao in self.fields['perfil'].choices
                    if opcao[0] != 'master'
                ]
            if 'is_superuser' in self.fields:
                self.fields['is_superuser'].disabled = True

    def clean(self):
        dados = super().clean()
        if (self.instance.pk and self.instance.is_master()
                and self.solicitante is not None
                and not self.solicitante.is_master()):
            raise forms.ValidationError(
                'Apenas usuários master podem editar contas master ou superusuário.'
            )
        perfil = dados.get('perfil')
        ativo = dados.get('ativo')
        is_superuser = dados.get('is_superuser', self.instance.is_superuser)
        if perfil is not None and ativo is not None:
            try:
                validar_ultimo_administrador(
                    self.instance, perfil, ativo, ativo, is_superuser,
                )
            except ValidationError as erro:
                self.add_error(campo_administrador_invalido(ativo, ativo), erro)
        return dados
