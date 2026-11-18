from django import forms
from django.contrib import admin
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction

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
            return validar_foto(foto)
        if foto is False and self.instance.foto:
            self._foto_removida = self.instance.foto.name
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

    def save_model(self, request, obj, form, change):
        nome_anterior = getattr(form, '_foto_original', '')
        super().save_model(request, obj, form, change)
        storage = obj._meta.get_field('foto').storage
        nome_removido = getattr(form, '_foto_removida', '')
        if nome_removido:
            transaction.on_commit(lambda: storage.delete(nome_removido))
        elif (form.files.get('foto') and nome_anterior
                and obj.foto.name != nome_anterior):
            transaction.on_commit(lambda: storage.delete(nome_anterior))

    def has_delete_permission(self, request, obj=None):
        return False
