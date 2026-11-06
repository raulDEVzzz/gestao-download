from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST

from parceiros.models import Parceiro

from .forms import ContribuicaoForm, DespesaForm, ProjetoForm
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


@login_required
def dashboard_financeiro(request):
    _exigir_acesso_financeiro(request.user)
    inicio, fim = _periodo(request)
    projeto_id = _inteiro(request.GET.get('projeto'))
    projeto = get_object_or_404(Projeto, pk=projeto_id) if projeto_id else None

    contribuicoes = Contribuicao.objects.filter(status='recebido')
    despesas = Despesa.objects.filter(status='pago')
    if projeto:
        contribuicoes = contribuicoes.filter(projeto=projeto)
        despesas = despesas.filter(projeto=projeto)
        projetos = [projeto]
    else:
        projetos = Projeto.objects.all()

    resumo = resumo_financeiro(
        filtrar_periodo(contribuicoes, inicio, fim),
        filtrar_periodo(despesas, inicio, fim),
        projetos,
        incluir_sem_projeto=projeto is None,
    )
    return render(request, 'financeiro/dashboard.html', {
        **resumo,
        'projetos': Projeto.objects.all(),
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
        projetos = projetos.filter(ativo=ativo == 'ativos')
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
        projeto = form.save()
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
    return render(request, 'financeiro/detalhe_projeto.html', {
        'projeto': projeto,
        'contribuicoes': projeto.contribuicoes.select_related('parceiro').all(),
        'despesas': projeto.despesas.all(),
        'recebido': recebido,
        'custo': custo,
        'saldo': recebido - custo,
    })


@login_required
def editar_projeto(request, pk):
    _exigir_gerenciar_financeiro(request.user)
    projeto = get_object_or_404(Projeto, pk=pk)
    form = ProjetoForm(request.POST or None, instance=projeto)
    if request.method == 'POST' and form.is_valid():
        form.save()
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
    projeto.ativo = not projeto.ativo
    projeto.save(update_fields=['ativo', 'atualizado_em'])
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
        'projetos': Projeto.objects.all(),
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
    form = ContribuicaoForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.instance.criado_por = request.user
        contribuicao = form.save()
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
    return render(request, 'financeiro/detalhe_contribuicao.html', {'contribuicao': contribuicao})


@login_required
def editar_contribuicao(request, pk):
    _exigir_gerenciar_financeiro(request.user)
    contribuicao = get_object_or_404(Contribuicao, pk=pk)
    form = ContribuicaoForm(request.POST or None, instance=contribuicao)
    if request.method == 'POST' and form.is_valid():
        form.save()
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
    contribuicao.status = 'cancelado'
    contribuicao.save(update_fields=['status', 'atualizado_em'])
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
        'projetos': Projeto.objects.all(),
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
    form = DespesaForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.instance.criado_por = request.user
        despesa = form.save()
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
    return render(request, 'financeiro/detalhe_despesa.html', {'despesa': despesa})


@login_required
def editar_despesa(request, pk):
    _exigir_gerenciar_financeiro(request.user)
    despesa = get_object_or_404(Despesa, pk=pk)
    form = DespesaForm(request.POST or None, instance=despesa)
    if request.method == 'POST' and form.is_valid():
        form.save()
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
    despesa.status = 'cancelado'
    despesa.save(update_fields=['status', 'atualizado_em'])
    messages.success(request, 'Despesa cancelada. O registro foi preservado.')
    return redirect('detalhe_despesa', pk=despesa.pk)
