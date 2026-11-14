from django import forms
from django.contrib import admin
from django.core.files.uploadedfile import UploadedFile

from .arquivos import validar_foto
from .forms import ValidacoesPacienteMixin
from .models import Paciente


class PacienteAdminForm(ValidacoesPacienteMixin, forms.ModelForm):
    class Meta:
        model = Paciente
        fields = '__all__'

    def clean_foto(self):
        foto = self.cleaned_data.get('foto')
        if isinstance(foto, UploadedFile):
            validar_foto(foto)
        return foto


@admin.register(Paciente)
class PacienteAdmin(admin.ModelAdmin):
    form = PacienteAdminForm
    # O Admin pode cadastrar e alterar pacientes, mas não pode criar vínculos
    # diretamente. Aprovações acontecem somente pelo fluxo da aplicação.
    exclude = ['profissionais']
    list_display = ['nome', 'data_nascimento', 'sexo', 'telefone_responsavel', 'ativo']
    list_filter = ['sexo', 'ativo']
    search_fields = ['nome', 'cpf', 'nome_responsavel']
    date_hierarchy = 'data_nascimento'

    def has_delete_permission(self, request, obj=None):
        return False
