from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from auditoria.models import LogAuditoria
from auditoria.services import registrar as registrar_log
from pacientes.busca import pks_com_texto_normalizado

from .forms import ParceiroForm
from .models import Parceiro


def _exigir_gerenciar_parceiros(user):
    if not (user.ativo and user.is_active and user.pode_gerenciar_parceiros()):
        raise PermissionDenied('Acesso restrito à gestão de parceiros.')


CAMPOS_AUDITADOS_PARCEIRO = (
    'nome', 'tipo', 'documento', 'contato_responsavel', 'telefone',
    'email', 'endereco', 'site', 'como_ajudou', 'observacoes',
)


def _dados_auditaveis_parceiro(parceiro):
    return {
        campo: getattr(parceiro, campo)
        for campo in CAMPOS_AUDITADOS_PARCEIRO
    }


def _campos_alterados_parceiro(antes, depois):
    return {
        campo: {'anterior': antes[campo], 'novo': depois[campo]}
        for campo in CAMPOS_AUDITADOS_PARCEIRO
        if antes[campo] != depois[campo]
    }


def _registrar_auditoria_parceiro(request, acao, detalhes):
    registrar_log(
        request, acao, usuario=request.user, detalhes=detalhes, obrigatorio=True,
    )


def _detalhes_parceiro(parceiro):
    return {
        'alvo_id': parceiro.pk,
        'alvo_nome': parceiro.nome,
        'tipo': parceiro.tipo,
        'ativo': parceiro.ativo,
    }


@login_required
def lista_parceiros(request):
    _exigir_gerenciar_parceiros(request.user)
    query = request.GET.get('q', '').strip()
    tipo = request.GET.get('tipo', '')
    if tipo not in dict(Parceiro.TIPO_CHOICES):
        tipo = ''
    ativo = request.GET.get('ativo', 'ativos')
    if ativo not in ('ativos', 'inativos', 'todos'):
        ativo = 'ativos'

    parceiros = Parceiro.objects.all()
    if ativo != 'todos':
        esta_ativo = ativo == 'ativos'
        parceiros = parceiros.filter(ativo=esta_ativo)
    if tipo:
        parceiros = parceiros.filter(tipo=tipo)
    if query:
        parceiros = parceiros.filter(pk__in=pks_com_texto_normalizado(
            parceiros, query, 'nome', 'documento', 'contato_responsavel', 'email',
            campos_documento=('documento',),
        ))

    page_obj = Paginator(parceiros.order_by('nome'), 12).get_page(request.GET.get('page'))
    return render(request, 'parceiros/lista_parceiros.html', {
        'page_obj': page_obj,
        'query': query,
        'tipo': tipo,
        'ativo': ativo,
        'tipos': Parceiro.TIPO_CHOICES,
    })


@login_required
def detalhe_parceiro(request, pk):
    _exigir_gerenciar_parceiros(request.user)
    parceiro = get_object_or_404(Parceiro, pk=pk)
    paginador = Paginator(
        parceiro.contribuicoes.select_related('projeto').order_by('-data', '-pk'),
        10,
    )
    page_obj = paginador.get_page(request.GET.get('page'))
    return render(request, 'parceiros/detalhe_parceiro.html', {
        'parceiro': parceiro,
        'page_obj': page_obj,
        'total_contribuicoes': paginador.count,
    })


@login_required
def criar_parceiro(request):
    _exigir_gerenciar_parceiros(request.user)
    form = ParceiroForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            parceiro = form.save()
            _registrar_auditoria_parceiro(
                request,
                LogAuditoria.ACAO_PARCEIRO_CRIADO,
                _detalhes_parceiro(parceiro),
            )
        messages.success(request, f'Parceiro "{parceiro.nome}" cadastrado com sucesso!')
        return redirect('detalhe_parceiro', pk=parceiro.pk)
    return render(request, 'parceiros/form_parceiro.html', {
        'form': form,
        'titulo': 'Novo Parceiro',
    })


@login_required
def editar_parceiro(request, pk):
    _exigir_gerenciar_parceiros(request.user)
    parceiro = get_object_or_404(Parceiro, pk=pk)
    dados_anteriores = (
        _dados_auditaveis_parceiro(parceiro) if request.method == 'POST' else None
    )
    form = ParceiroForm(request.POST or None, instance=parceiro)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            parceiro = form.save()
            detalhes = _detalhes_parceiro(parceiro)
            detalhes['campos_alterados'] = _campos_alterados_parceiro(
                dados_anteriores, _dados_auditaveis_parceiro(parceiro),
            )
            _registrar_auditoria_parceiro(
                request, LogAuditoria.ACAO_PARCEIRO_EDITADO, detalhes,
            )
        messages.success(request, f'Parceiro "{parceiro.nome}" atualizado com sucesso!')
        return redirect('detalhe_parceiro', pk=parceiro.pk)
    return render(request, 'parceiros/form_parceiro.html', {
        'form': form,
        'titulo': 'Editar Parceiro',
        'parceiro': parceiro,
    })


@login_required
@require_POST
def alternar_ativo_parceiro(request, pk):
    _exigir_gerenciar_parceiros(request.user)
    parceiro = get_object_or_404(Parceiro, pk=pk)
    motivo = ' '.join(request.POST.get('motivo', '').split())
    with transaction.atomic():
        ativo_anterior = parceiro.ativo
        parceiro.ativo = not parceiro.ativo
        parceiro.save(update_fields=['ativo', 'atualizado_em'])
        detalhes = _detalhes_parceiro(parceiro)
        detalhes['ativo_anterior'] = ativo_anterior
        if parceiro.ativo:
            acao = LogAuditoria.ACAO_PARCEIRO_REATIVADO
        else:
            acao = LogAuditoria.ACAO_PARCEIRO_DESATIVADO
            detalhes['motivo'] = motivo
        _registrar_auditoria_parceiro(request, acao, detalhes)
    if parceiro.ativo:
        messages.success(request, f'Parceiro "{parceiro.nome}" reativado.')
    else:
        messages.success(request, f'Parceiro "{parceiro.nome}" desativado. O histórico foi preservado.')
    return redirect('detalhe_parceiro', pk=pk)
