from django.contrib import admin
from .models import Prontuario


@admin.register(Prontuario)
class ProntuarioAdmin(admin.ModelAdmin):
    list_display = ['paciente', 'profissional', 'tipo_consulta', 'data_consulta']
    list_filter = ['tipo_consulta', 'profissional']
    search_fields = ['paciente__nome', 'profissional__first_name']
    date_hierarchy = 'data_consulta'
    readonly_fields = ['data_criacao', 'data_atualizacao']

    def has_delete_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
