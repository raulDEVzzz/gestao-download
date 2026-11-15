from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render
from django.utils.dateparse import parse_date

from usuarios.models import Usuario

from .models import LogAuditoria


def _parametro(request, *nomes):
    for nome in nomes:
        valor = (request.GET.get(nome) or '').strip()
        if valor:
            return valor
    return ''


def _data_filtro(request, nome, rotulo):
    """Lê e valida uma data, preservando o texto digitado pelo usuário.

    Quando a data é inválida, o filtro correspondente é ignorado (os demais
    filtros continuam valendo) e uma mensagem de erro identifica o campo. O
    valor original é devolvido para permanecer no formulário.
    """
    valor = _parametro(request, nome, f'data_{nome}')
    if not valor:
        return '', None
    try:
        data = parse_date(valor)
    except ValueError:
        data = None
    if data is None:
        messages.error(
            request,
            f'{rotulo} inválida ("{valor}"). Use o formato AAAA-MM-DD; '
            'este filtro de data foi ignorado.',
        )
    return valor, data


@login_required
def lista_auditoria(request):
    if not request.user.is_admin():
        raise PermissionDenied('Acesso restrito a administradores.')

    logs = (
        LogAuditoria.objects.select_related('usuario', 'paciente')
        .order_by('-criado_em', '-pk')
    )
    filtros = {'usuario': '', 'acao': '', 'paciente': '', 'inicio': '', 'fim': ''}

    usuario_param = _parametro(request, 'usuario')
    if usuario_param:
        filtros['usuario'] = usuario_param
        if usuario_param.isdigit():
            # O select envia o PK. O snapshot guarda apenas o username, então
            # usuários excluídos só são alcançáveis pelo filtro por username.
            logs = logs.filter(usuario_id=usuario_param)
        else:
            logs = logs.filter(
                Q(usuario__username__iexact=usuario_param)
                | Q(usuario_identificador__iexact=usuario_param)
            )

    acao_param = _parametro(request, 'acao')
    if acao_param in dict(LogAuditoria.ACAO_CHOICES):
        filtros['acao'] = acao_param
        logs = logs.filter(acao=acao_param)

    paciente_param = _parametro(request, 'paciente')
    if paciente_param:
        filtros['paciente'] = paciente_param
        # Os identificadores de snapshot são texto; a comparação por ID também
        # usa texto para alcançar logs cujo vínculo já foi anulado.
        if paciente_param.isdigit():
            logs = logs.filter(
                Q(paciente_id=paciente_param)
                | Q(paciente_identificador=paciente_param)
            )
        else:
            logs = logs.filter(
                Q(paciente__nome__icontains=paciente_param)
                | Q(paciente_nome__icontains=paciente_param)
            )

    inicio, data_inicio = _data_filtro(request, 'inicio', 'Data inicial')
    filtros['inicio'] = inicio
    if data_inicio:
        logs = logs.filter(criado_em__date__gte=data_inicio)

    fim, data_fim = _data_filtro(request, 'fim', 'Data final')
    filtros['fim'] = fim
    if data_fim:
        logs = logs.filter(criado_em__date__lte=data_fim)

    paginator = Paginator(logs, 25)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'auditoria/lista_auditoria.html', {
        'page_obj': page_obj,
        'acoes': LogAuditoria.ACAO_CHOICES,
        'usuarios': Usuario.objects.only(
            'pk', 'first_name', 'last_name', 'username',
        ).order_by('first_name', 'last_name', 'username'),
        'filtros': filtros,
    })
