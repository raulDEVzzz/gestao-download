from django.contrib import admin

from .models import Parceiro


@admin.register(Parceiro)
class ParceiroAdmin(admin.ModelAdmin):
    list_display = ['nome', 'tipo', 'documento', 'contato_responsavel', 'telefone', 'ativo']
    list_filter = ['tipo', 'ativo']
    search_fields = ['nome', 'documento', 'contato_responsavel', 'email']
    readonly_fields = ['criado_em', 'atualizado_em']

    def has_delete_permission(self, request, obj=None):
        return False
