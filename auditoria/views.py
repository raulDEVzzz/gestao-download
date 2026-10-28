from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.shortcuts import render
from django.utils.dateparse import parse_date

from pacientes.models import Paciente
from usuarios.models import Usuario

from .models import LogAuditoria


def _parametro(request, *nomes):
    for nome in nomes:
        valor = (request.GET.get(nome) or '').strip()
        if valor:
            return valor
    return ''


@login_required
def lista_auditoria(request):
    if not request.user.is_admin():
        raise PermissionDenied('Acesso restrito a administradores.')

    logs = LogAuditoria.objects.select_related('usuario', 'paciente').order_by('-criado_em', '-pk')
    filtros = {'usuario': '', 'acao': '', 'paciente': '', 'inicio': '', 'fim': ''}

    usuario_param = _parametro(request, 'usuario')
    if usuario_param:
        filtros['usuario'] = usuario_param
        if usuario_param.isdigit():
            logs = logs.filter(usuario_id=usuario_param)
        else:
            logs = logs.filter(usuario__username__iexact=usuario_param)

    acao_param = _parametro(request, 'acao')
    if acao_param in dict(LogAuditoria.ACAO_CHOICES):
        filtros['acao'] = acao_param
        logs = logs.filter(acao=acao_param)

    paciente_param = _parametro(request, 'paciente')
    if paciente_param:
        filtros['paciente'] = paciente_param
        if paciente_param.isdigit():
            logs = logs.filter(paciente_id=paciente_param)
        else:
            logs = logs.filter(paciente__nome__icontains=paciente_param)

    inicio = parse_date(_parametro(request, 'inicio', 'data_inicio'))
    if inicio:
        filtros['inicio'] = inicio.isoformat()
        logs = logs.filter(criado_em__date__gte=inicio)

    fim = parse_date(_parametro(request, 'fim', 'data_fim'))
    if fim:
        filtros['fim'] = fim.isoformat()
        logs = logs.filter(criado_em__date__lte=fim)

    paginator = Paginator(logs, 25)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'auditoria/lista_auditoria.html', {
        'page_obj': page_obj,
        'acoes': LogAuditoria.ACAO_CHOICES,
        'usuarios': Usuario.objects.order_by('first_name', 'last_name', 'username'),
        'pacientes': Paciente.objects.order_by('nome'),
        'filtros': filtros,
    })
