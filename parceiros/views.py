from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from pacientes.busca import pks_com_texto_normalizado

from .forms import ParceiroForm
from .models import Parceiro


def _exigir_gerenciar_parceiros(user):
    if not (user.ativo and user.is_active and user.pode_gerenciar_parceiros()):
        raise PermissionDenied('Acesso restrito à gestão de parceiros.')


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
        parceiros = parceiros.filter(ativo=ativo == 'ativos')
    if tipo:
        parceiros = parceiros.filter(tipo=tipo)
    if query:
        parceiros = parceiros.filter(pk__in=pks_com_texto_normalizado(
            parceiros, query, 'nome', 'documento', 'contato_responsavel', 'email',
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
    return render(request, 'parceiros/detalhe_parceiro.html', {
        'parceiro': parceiro,
        'contribuicoes': parceiro.contribuicoes.select_related('projeto').order_by('-data', '-pk'),
    })


@login_required
def criar_parceiro(request):
    _exigir_gerenciar_parceiros(request.user)
    form = ParceiroForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        parceiro = form.save()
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
    form = ParceiroForm(request.POST or None, instance=parceiro)
    if request.method == 'POST' and form.is_valid():
        form.save()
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
    parceiro.ativo = not parceiro.ativo
    parceiro.save(update_fields=['ativo', 'atualizado_em'])
    if parceiro.ativo:
        messages.success(request, f'Parceiro "{parceiro.nome}" reativado.')
    else:
        messages.success(request, f'Parceiro "{parceiro.nome}" desativado. O histórico foi preservado.')
    return redirect('detalhe_parceiro', pk=pk)
