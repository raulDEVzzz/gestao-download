from django.contrib import admin

from .models import LogAuditoria


@admin.register(LogAuditoria)
class LogAuditoriaAdmin(admin.ModelAdmin):
    list_display = ['criado_em', 'usuario', 'acao', 'paciente', 'ip']
    list_filter = ['acao', 'usuario']
    search_fields = ['usuario__username', 'paciente__nome', 'ip']
    date_hierarchy = 'criado_em'
    readonly_fields = ['usuario', 'acao', 'paciente', 'detalhes', 'ip', 'criado_em']

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
