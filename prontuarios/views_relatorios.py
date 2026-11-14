from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.text import slugify

from auditoria.models import LogAuditoria
from auditoria.services import registrar as registrar_log
from core import acesso
from pacientes.permissoes import exigir_pode_gerar_relatorios
from usuarios import seguranca

from .forms_relatorios import FiltroRelatorio
from .models import Prontuario
from .relatorios import gerar_docx, gerar_pdf


@login_required
def relatorios_prontuarios(request):
    motivos = acesso.motivos_bloqueio(request.user, seguranca.obter_ip(request), timezone.now())
    if motivos:
        inicio, fim = acesso.faixa_horaria()
        return render(request, 'usuarios/acesso_restrito.html', {
            'motivos': motivos,
            'horario_inicio': inicio,
            'horario_fim': fim,
        }, status=403)
    exigir_pode_gerar_relatorios(request.user)
    if request.method != 'POST':
        return render(
            request,
            'prontuarios/relatorios.html',
            {'form': FiltroRelatorio(user=request.user)},
        )

    # request.POST é um QueryDict: o campo múltiplo de profissionais é lido
    # via request.POST.getlist('profissional') pelo ModelMultipleChoiceField.
    form = FiltroRelatorio(request.POST, user=request.user)
    if not form.is_valid():
        return render(request, 'prontuarios/relatorios.html', {'form': form})

    filtros = form.cleaned_data
    registros = Prontuario.objects.filter(
        paciente=filtros['paciente'],
    ).select_related('paciente', 'profissional').order_by('data_consulta', 'pk')
    if filtros['inicio']:
        registros = registros.filter(data_consulta__gte=filtros['inicio'])
    if filtros['fim']:
        registros = registros.filter(data_consulta__lte=filtros['fim'])
    if filtros['profissional']:
        registros = registros.filter(profissional__in=filtros['profissional'])

    if filtros['formato'] == 'pdf':
        conteudo = gerar_pdf(filtros['paciente'], registros, request.user)
        mime, extensao = 'application/pdf', 'pdf'
    else:
        conteudo = gerar_docx(filtros['paciente'], registros, request.user)
        mime = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        extensao = 'docx'

    registrar_log(
        request,
        LogAuditoria.ACAO_RELATORIO_GERADO,
        usuario=request.user,
        paciente=filtros['paciente'],
        detalhes={
            'formato': filtros['formato'],
            'inicio': filtros['inicio'].isoformat() if filtros['inicio'] else None,
            'fim': filtros['fim'].isoformat() if filtros['fim'] else None,
            'profissionais': [profissional.pk for profissional in filtros['profissional']],
        },
        obrigatorio=False,
    )

    nome = (slugify(filtros['paciente'].nome) or 'paciente')[:50]
    data = timezone.localdate().strftime('%Y%m%d')
    resposta = HttpResponse(conteudo, content_type=mime)
    resposta['Content-Disposition'] = f'attachment; filename="relatorio_{nome}_{data}.{extensao}"'
    resposta['Cache-Control'] = 'private, no-store'
    return resposta
