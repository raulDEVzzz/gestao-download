from datetime import date, datetime
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST

from auditoria.models import LogAuditoria
from auditoria.services import registrar as registrar_log
from parceiros.models import Parceiro

from .forms import CancelamentoForm, ContribuicaoForm, DespesaForm, ProjetoForm
from .models import Contribuicao, Despesa, Projeto
from .services import filtrar_periodo, resumo_financeiro


def _exigir_acesso_financeiro(user):
    if not (user.ativo and user.is_active and user.pode_acessar_financeiro()):
        raise PermissionDenied('Acesso restrito ao financeiro.')


def _exigir_gerenciar_financeiro(user):
    if not (user.ativo and user.is_active and user.pode_gerenciar_financeiro()):
        raise PermissionDenied('Acesso restrito à gestão financeira.')


def _inteiro(valor):
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def _periodo(request):
    inicio = parse_date(request.GET.get('data_inicio', '').strip())
    fim = parse_date(request.GET.get('data_fim', '').strip())
    return inicio, fim


def _projeto_inicial(request):
    """Projeto ativo informado na query string, apenas em requisições GET."""
    if request.method != 'GET':
        return None
    projeto_id = _inteiro(request.GET.get('projeto'))
    if not projeto_id:
        return None
    return Projeto.objects.filter(pk=projeto_id, ativo=True).first()


CAMPOS_AUDITADOS_PROJETO = (
    'nome', 'descricao', 'data_inicio', 'data_fim',
    'orcamento_previsto', 'status', 'parceiros',
)
CAMPOS_AUDITADOS_CONTRIBUICAO = (
    'parceiro_id', 'doador_nome', 'projeto_id', 'valor', 'data',
    'forma_pagamento', 'status', 'observacoes',
)
CAMPOS_AUDITADOS_DESPESA = (
    'descricao', 'categoria', 'projeto_id', 'fornecedor', 'valor',
    'data', 'forma_pagamento', 'status', 'observacoes',
)


def _valor_auditavel_financeiro(valor):
    if isinstance(valor, Decimal):
        return str(valor)
    if isinstance(valor, (date, datetime)):
        return valor.isoformat()
    return valor


def _dados_auditaveis_financeiro(instancia, campos):
    dados = {}
    for campo in campos:
        if campo == 'parceiros':
            valor = list(instancia.parceiros.order_by('pk').values_list('pk', flat=True))
        else:
            valor = getattr(instancia, campo)
        dados[campo] = _valor_auditavel_financeiro(valor)
    return dados


def _campos_alterados_financeiro(antes, depois, campos):
    return {
        campo: {'anterior': antes[campo], 'novo': depois[campo]}
        for campo in campos
        if antes[campo] != depois[campo]
    }


def _registrar_auditoria_financeira(request, acao, detalhes):
    registrar_log(
        request, acao, usuario=request.user, detalhes=detalhes, obrigatorio=True,
    )


def _detalhes_projeto(projeto):
    return {
        'alvo_id': projeto.pk,
        'alvo_nome': projeto.nome,
        'status': projeto.status,
        'ativo': projeto.ativo,
    }


def _descricao_contribuicao(contribuicao):
    if contribuicao.parceiro_id:
        return contribuicao.parceiro.nome
    return contribuicao.doador_nome


def _detalhes_contribuicao(contribuicao):
    return {
        'alvo_id': contribuicao.pk,
        'alvo_descricao': _descricao_contribuicao(contribuicao),
        'valor': str(contribuicao.valor),
        'status': contribuicao.status,
        'projeto_id': contribuicao.projeto_id,
    }


def _detalhes_despesa(despesa):
    return {
        'alvo_id': despesa.pk,
        'alvo_descricao': despesa.descricao,
        'valor': str(despesa.valor),
        'status': despesa.status,
        'projeto_id': despesa.projeto_id,
    }


@login_required
def dashboard_financeiro(request):
    _exigir_acesso_financeiro(request.user)
    inicio, fim = _periodo(request)
    projeto_id = _inteiro(request.GET.get('projeto'))
    projeto = get_object_or_404(Projeto, pk=projeto_id, ativo=True) if projeto_id else None

    contribuicoes = Contribuicao.objects.filter(status='recebido')
    despesas = Despesa.objects.filter(status='pago')
    if projeto:
        contribuicoes = contribuicoes.filter(projeto=projeto)
        despesas = despesas.filter(projeto=projeto)
        projetos = [projeto]
    else:
        # Sem filtro: o resumo só mostra projetos ativos. Os totais
        # acompanham as linhas visíveis (projetos ativos + sem projeto);
        # lançamentos de projetos inativos ficam fora do painel, mas o
        # histórico continua acessível pela lista de projetos/detalhe.
        projetos = Projeto.objects.filter(ativo=True)
        visiveis = Q(projeto__isnull=True) | Q(projeto__ativo=True)
        contribuicoes = contribuicoes.filter(visiveis)
        despesas = despesas.filter(visiveis)

    resumo = resumo_financeiro(
        filtrar_periodo(contribuicoes, inicio, fim),
        filtrar_periodo(despesas, inicio, fim),
        projetos,
        incluir_sem_projeto=projeto is None,
    )
    return render(request, 'financeiro/dashboard.html', {
        **resumo,
        'projetos': Projeto.objects.filter(ativo=True),
        'projeto_selecionado': projeto,
        'data_inicio': request.GET.get('data_inicio', ''),
        'data_fim': request.GET.get('data_fim', ''),
    })


@login_required
def lista_projetos(request):
    _exigir_acesso_financeiro(request.user)
    status = request.GET.get('status', '')
    if status not in dict(Projeto.STATUS_CHOICES):
        status = ''
    ativo = request.GET.get('ativo', 'ativos')
    if ativo not in ('ativos', 'inativos', 'todos'):
        ativo = 'ativos'

    projetos = Projeto.objects.all()
    if ativo != 'todos':
        esta_ativo = ativo == 'ativos'
        projetos = projetos.filter(ativo=esta_ativo)
    if status:
        projetos = projetos.filter(status=status)

    page_obj = Paginator(projetos.order_by('nome'), 15).get_page(request.GET.get('page'))
    return render(request, 'financeiro/lista_projetos.html', {
        'page_obj': page_obj,
        'status': status,
        'ativo': ativo,
        'status_choices': Projeto.STATUS_CHOICES,
    })


@login_required
def criar_projeto(request):
    _exigir_gerenciar_financeiro(request.user)
    form = ProjetoForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            projeto = form.save()
            _registrar_auditoria_financeira(
                request,
                LogAuditoria.ACAO_PROJETO_CRIADO,
                _detalhes_projeto(projeto),
            )
        messages.success(request, f'Projeto "{projeto.nome}" cadastrado com sucesso!')
        return redirect('detalhe_projeto', pk=projeto.pk)
    return render(request, 'financeiro/form_projeto.html', {
        'form': form,
        'titulo': 'Novo Projeto',
    })


@login_required
def detalhe_projeto(request, pk):
    _exigir_acesso_financeiro(request.user)
    projeto = get_object_or_404(Projeto, pk=pk)
    recebido = projeto.contribuicoes.filter(status='recebido').aggregate(total=Sum('valor'))['total']
    custo = projeto.despesas.filter(status='pago').aggregate(total=Sum('valor'))['total']
    recebido = recebido or Decimal('0.00')
    custo = custo or Decimal('0.00')
    paginador_contribuicoes = Paginator(
        projeto.contribuicoes.select_related('parceiro').order_by('-data', '-pk'),
        10,
    )
    paginador_despesas = Paginator(projeto.despesas.order_by('-data', '-pk'), 10)
    page_contribuicoes = paginador_contribuicoes.get_page(
        request.GET.get('pagina_contribuicoes'),
    )
    page_despesas = paginador_despesas.get_page(request.GET.get('pagina_despesas'))
    return render(request, 'financeiro/detalhe_projeto.html', {
        'projeto': projeto,
        'page_contribuicoes': page_contribuicoes,
        'page_despesas': page_despesas,
        'total_contribuicoes': paginador_contribuicoes.count,
        'total_despesas': paginador_despesas.count,
        'recebido': recebido,
        'custo': custo,
        'saldo': recebido - custo,
    })


@login_required
def editar_projeto(request, pk):
    _exigir_gerenciar_financeiro(request.user)
    projeto = get_object_or_404(Projeto, pk=pk)
    dados_anteriores = (
        _dados_auditaveis_financeiro(projeto, CAMPOS_AUDITADOS_PROJETO)
        if request.method == 'POST' else None
    )
    form = ProjetoForm(request.POST or None, instance=projeto)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            projeto = form.save()
            detalhes = _detalhes_projeto(projeto)
            detalhes['campos_alterados'] = _campos_alterados_financeiro(
                dados_anteriores,
                _dados_auditaveis_financeiro(projeto, CAMPOS_AUDITADOS_PROJETO),
                CAMPOS_AUDITADOS_PROJETO,
            )
            _registrar_auditoria_financeira(
                request, LogAuditoria.ACAO_PROJETO_EDITADO, detalhes,
            )
        messages.success(request, f'Projeto "{projeto.nome}" atualizado com sucesso!')
        return redirect('detalhe_projeto', pk=projeto.pk)
    return render(request, 'financeiro/form_projeto.html', {
        'form': form,
        'titulo': 'Editar Projeto',
        'projeto': projeto,
    })


@login_required
@require_POST
def alternar_ativo_projeto(request, pk):
    _exigir_gerenciar_financeiro(request.user)
    projeto = get_object_or_404(Projeto, pk=pk)
    with transaction.atomic():
        ativo_anterior = projeto.ativo
        projeto.ativo = not projeto.ativo
        projeto.save(update_fields=['ativo', 'atualizado_em'])
        detalhes = _detalhes_projeto(projeto)
        detalhes['ativo_anterior'] = ativo_anterior
        _registrar_auditoria_financeira(
            request,
            LogAuditoria.ACAO_PROJETO_REATIVADO
            if projeto.ativo else LogAuditoria.ACAO_PROJETO_DESATIVADO,
            detalhes,
        )
    if projeto.ativo:
        messages.success(request, f'Projeto "{projeto.nome}" reativado.')
    else:
        messages.success(request, f'Projeto "{projeto.nome}" desativado. O histórico foi preservado.')
    return redirect('detalhe_projeto', pk=projeto.pk)


@login_required
def lista_contribuicoes(request):
    _exigir_acesso_financeiro(request.user)
    inicio, fim = _periodo(request)
    projeto_id = _inteiro(request.GET.get('projeto'))
    parceiro_id = _inteiro(request.GET.get('parceiro'))
    status = request.GET.get('status', '')
    if status not in dict(Contribuicao.STATUS_CHOICES):
        status = ''

    contribuicoes = Contribuicao.objects.select_related('parceiro', 'projeto')
    contribuicoes = filtrar_periodo(contribuicoes, inicio, fim)
    if projeto_id:
        contribuicoes = contribuicoes.filter(projeto_id=projeto_id)
    if parceiro_id:
        contribuicoes = contribuicoes.filter(parceiro_id=parceiro_id)
    if status:
        contribuicoes = contribuicoes.filter(status=status)

    page_obj = Paginator(contribuicoes, 15).get_page(request.GET.get('page'))
    return render(request, 'financeiro/lista_contribuicoes.html', {
        'page_obj': page_obj,
        'projetos': Projeto.objects.filter(ativo=True),
        'parceiros': Parceiro.objects.all(),
        'status_choices': Contribuicao.STATUS_CHOICES,
        'projeto_id': projeto_id,
        'parceiro_id': parceiro_id,
        'status': status,
        'data_inicio': request.GET.get('data_inicio', ''),
        'data_fim': request.GET.get('data_fim', ''),
    })


@login_required
def criar_contribuicao(request):
    _exigir_gerenciar_financeiro(request.user)
    projeto_inicial = _projeto_inicial(request)
    form = ContribuicaoForm(
        request.POST or None,
        initial={'projeto': projeto_inicial.pk} if projeto_inicial else None,
    )
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            form.instance.criado_por = request.user
            contribuicao = form.save()
            _registrar_auditoria_financeira(
                request,
                LogAuditoria.ACAO_CONTRIBUICAO_CRIADA,
                _detalhes_contribuicao(contribuicao),
            )
        messages.success(request, 'Contribuição registrada com sucesso!')
        return redirect('detalhe_contribuicao', pk=contribuicao.pk)
    return render(request, 'financeiro/form_contribuicao.html', {
        'form': form,
        'titulo': 'Nova Contribuição',
    })


@login_required
def detalhe_contribuicao(request, pk):
    _exigir_acesso_financeiro(request.user)
    contribuicao = get_object_or_404(
        Contribuicao.objects.select_related('parceiro', 'projeto', 'criado_por'), pk=pk,
    )
    return render(request, 'financeiro/detalhe_contribuicao.html', {
        'contribuicao': contribuicao,
        'form_cancelamento': CancelamentoForm(),
    })


@login_required
def editar_contribuicao(request, pk):
    _exigir_gerenciar_financeiro(request.user)
    contribuicao = get_object_or_404(Contribuicao, pk=pk)
    if contribuicao.status == 'cancelado':
        messages.error(request, 'Contribuições canceladas não podem ser editadas.')
        return redirect('detalhe_contribuicao', pk=contribuicao.pk)
    dados_anteriores = (
        _dados_auditaveis_financeiro(contribuicao, CAMPOS_AUDITADOS_CONTRIBUICAO)
        if request.method == 'POST' else None
    )
    form = ContribuicaoForm(request.POST or None, instance=contribuicao)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            contribuicao = form.save()
            detalhes = _detalhes_contribuicao(contribuicao)
            detalhes['campos_alterados'] = _campos_alterados_financeiro(
                dados_anteriores,
                _dados_auditaveis_financeiro(contribuicao, CAMPOS_AUDITADOS_CONTRIBUICAO),
                CAMPOS_AUDITADOS_CONTRIBUICAO,
            )
            _registrar_auditoria_financeira(
                request, LogAuditoria.ACAO_CONTRIBUICAO_EDITADA, detalhes,
            )
        messages.success(request, 'Contribuição atualizada com sucesso!')
        return redirect('detalhe_contribuicao', pk=contribuicao.pk)
    return render(request, 'financeiro/form_contribuicao.html', {
        'form': form,
        'titulo': 'Editar Contribuição',
        'contribuicao': contribuicao,
    })


@login_required
@require_POST
def cancelar_contribuicao(request, pk):
    _exigir_gerenciar_financeiro(request.user)
    contribuicao = get_object_or_404(Contribuicao, pk=pk)
    form = CancelamentoForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'Informe a justificativa do cancelamento.')
        return redirect('detalhe_contribuicao', pk=contribuicao.pk)
    motivo = form.cleaned_data['motivo']
    with transaction.atomic():
        contribuicao = Contribuicao.objects.select_for_update().get(pk=contribuicao.pk)
        if contribuicao.status == 'cancelado':
            messages.info(request, 'Esta contribuição já está cancelada.')
            return redirect('detalhe_contribuicao', pk=contribuicao.pk)
        status_anterior = contribuicao.status
        contribuicao.status = 'cancelado'
        contribuicao.save(update_fields=['status', 'atualizado_em'])
        detalhes = _detalhes_contribuicao(contribuicao)
        detalhes.update({'status_anterior': status_anterior, 'motivo': motivo})
        _registrar_auditoria_financeira(
            request, LogAuditoria.ACAO_CONTRIBUICAO_CANCELADA, detalhes,
        )
    messages.success(request, 'Contribuição cancelada. O registro foi preservado.')
    return redirect('detalhe_contribuicao', pk=contribuicao.pk)


@login_required
def lista_despesas(request):
    _exigir_acesso_financeiro(request.user)
    inicio, fim = _periodo(request)
    projeto_id = _inteiro(request.GET.get('projeto'))
    categoria = request.GET.get('categoria', '')
    if categoria not in dict(Despesa.CATEGORIA_CHOICES):
        categoria = ''
    status = request.GET.get('status', '')
    if status not in dict(Despesa.STATUS_CHOICES):
        status = ''

    despesas = Despesa.objects.select_related('projeto')
    despesas = filtrar_periodo(despesas, inicio, fim)
    if projeto_id:
        despesas = despesas.filter(projeto_id=projeto_id)
    if categoria:
        despesas = despesas.filter(categoria=categoria)
    if status:
        despesas = despesas.filter(status=status)

    page_obj = Paginator(despesas, 15).get_page(request.GET.get('page'))
    return render(request, 'financeiro/lista_despesas.html', {
        'page_obj': page_obj,
        'projetos': Projeto.objects.filter(ativo=True),
        'categorias': Despesa.CATEGORIA_CHOICES,
        'status_choices': Despesa.STATUS_CHOICES,
        'projeto_id': projeto_id,
        'categoria': categoria,
        'status': status,
        'data_inicio': request.GET.get('data_inicio', ''),
        'data_fim': request.GET.get('data_fim', ''),
    })


@login_required
def criar_despesa(request):
    _exigir_gerenciar_financeiro(request.user)
    projeto_inicial = _projeto_inicial(request)
    form = DespesaForm(
        request.POST or None,
        initial={'projeto': projeto_inicial.pk} if projeto_inicial else None,
    )
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            form.instance.criado_por = request.user
            despesa = form.save()
            _registrar_auditoria_financeira(
                request,
                LogAuditoria.ACAO_DESPESA_REGISTRADA,
                _detalhes_despesa(despesa),
            )
        messages.success(request, 'Despesa registrada com sucesso!')
        return redirect('detalhe_despesa', pk=despesa.pk)
    return render(request, 'financeiro/form_despesa.html', {
        'form': form,
        'titulo': 'Nova Despesa',
    })


@login_required
def detalhe_despesa(request, pk):
    _exigir_acesso_financeiro(request.user)
    despesa = get_object_or_404(
        Despesa.objects.select_related('projeto', 'criado_por'), pk=pk,
    )
    return render(request, 'financeiro/detalhe_despesa.html', {
        'despesa': despesa,
        'form_cancelamento': CancelamentoForm(),
    })


@login_required
def editar_despesa(request, pk):
    _exigir_gerenciar_financeiro(request.user)
    despesa = get_object_or_404(Despesa, pk=pk)
    if despesa.status == 'cancelado':
        messages.error(request, 'Despesas canceladas não podem ser editadas.')
        return redirect('detalhe_despesa', pk=despesa.pk)
    dados_anteriores = (
        _dados_auditaveis_financeiro(despesa, CAMPOS_AUDITADOS_DESPESA)
        if request.method == 'POST' else None
    )
    form = DespesaForm(request.POST or None, instance=despesa)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            despesa = form.save()
            detalhes = _detalhes_despesa(despesa)
            detalhes['campos_alterados'] = _campos_alterados_financeiro(
                dados_anteriores,
                _dados_auditaveis_financeiro(despesa, CAMPOS_AUDITADOS_DESPESA),
                CAMPOS_AUDITADOS_DESPESA,
            )
            _registrar_auditoria_financeira(
                request, LogAuditoria.ACAO_DESPESA_EDITADA, detalhes,
            )
        messages.success(request, 'Despesa atualizada com sucesso!')
        return redirect('detalhe_despesa', pk=despesa.pk)
    return render(request, 'financeiro/form_despesa.html', {
        'form': form,
        'titulo': 'Editar Despesa',
        'despesa': despesa,
    })


@login_required
@require_POST
def cancelar_despesa(request, pk):
    _exigir_gerenciar_financeiro(request.user)
    despesa = get_object_or_404(Despesa, pk=pk)
    form = CancelamentoForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'Informe a justificativa do cancelamento.')
        return redirect('detalhe_despesa', pk=despesa.pk)
    motivo = form.cleaned_data['motivo']
    with transaction.atomic():
        despesa = Despesa.objects.select_for_update().get(pk=despesa.pk)
        if despesa.status == 'cancelado':
            messages.info(request, 'Esta despesa já está cancelada.')
            return redirect('detalhe_despesa', pk=despesa.pk)
        status_anterior = despesa.status
        despesa.status = 'cancelado'
        despesa.save(update_fields=['status', 'atualizado_em'])
        detalhes = _detalhes_despesa(despesa)
        detalhes.update({'status_anterior': status_anterior, 'motivo': motivo})
        _registrar_auditoria_financeira(
            request, LogAuditoria.ACAO_DESPESA_CANCELADA, detalhes,
        )
    messages.success(request, 'Despesa cancelada. O registro foi preservado.')
    return redirect('detalhe_despesa', pk=despesa.pk)
