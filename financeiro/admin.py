from django.contrib import admin

from .models import Contribuicao, Despesa, Projeto


@admin.register(Projeto)
class ProjetoAdmin(admin.ModelAdmin):
    list_display = ['nome', 'status', 'data_inicio', 'data_fim', 'orcamento_previsto', 'ativo']
    list_filter = ['status', 'ativo']
    search_fields = ['nome', 'descricao']
    filter_horizontal = ['parceiros']
    readonly_fields = ['criado_em', 'atualizado_em']

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Contribuicao)
class ContribuicaoAdmin(admin.ModelAdmin):
    list_display = ['parceiro', 'doador_nome', 'projeto', 'valor', 'data', 'status']
    list_filter = ['status', 'forma_pagamento', 'projeto']
    search_fields = ['parceiro__nome', 'doador_nome', 'observacoes']
    readonly_fields = ['criado_por', 'criado_em', 'atualizado_em']

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        if not obj.criado_por_id:
            obj.criado_por = request.user
        super().save_model(request, obj, form, change)


@admin.register(Despesa)
class DespesaAdmin(admin.ModelAdmin):
    list_display = ['descricao', 'categoria', 'projeto', 'valor', 'data', 'status']
    list_filter = ['status', 'categoria', 'forma_pagamento', 'projeto']
    search_fields = ['descricao', 'fornecedor', 'observacoes']
    readonly_fields = ['criado_por', 'criado_em', 'atualizado_em']

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        if not obj.criado_por_id:
            obj.criado_por = request.user
        super().save_model(request, obj, form, change)
