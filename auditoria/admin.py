from django.contrib import admin

from .models import LogAuditoria


@admin.register(LogAuditoria)
class LogAuditoriaAdmin(admin.ModelAdmin):
    list_display = ('criado_em', 'usuario_exibicao', 'acao', 'paciente_exibicao', 'ip')
    list_filter = ('acao', 'usuario')
    list_select_related = ('usuario', 'paciente')
    search_fields = (
        'usuario__username', 'usuario_identificador', 'usuario_nome',
        'paciente__nome', 'paciente_nome', 'ip',
    )
    date_hierarchy = 'criado_em'
    readonly_fields = (
        'usuario', 'usuario_identificador', 'usuario_nome',
        'acao', 'paciente', 'paciente_identificador', 'paciente_nome',
        'detalhes', 'ip', 'criado_em',
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
