from django.contrib import admin

from .forms import ParceiroForm
from .models import Parceiro


class ParceiroAdminForm(ParceiroForm):
    class Meta(ParceiroForm.Meta):
        fields = [*ParceiroForm.Meta.fields, 'ativo']


@admin.register(Parceiro)
class ParceiroAdmin(admin.ModelAdmin):
    form = ParceiroAdminForm
    list_display = ['nome', 'tipo', 'documento', 'contato_responsavel', 'telefone', 'ativo']
    list_filter = ['tipo', 'ativo']
    search_fields = ['nome', 'documento', 'contato_responsavel', 'email']
    readonly_fields = ['criado_em', 'atualizado_em']

    def has_delete_permission(self, request, obj=None):
        return False
