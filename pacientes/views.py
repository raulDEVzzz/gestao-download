import calendar
import mimetypes

from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q, Exists, OuterRef
from django.http import FileResponse, Http404
from django.utils import timezone
from datetime import date, timedelta, datetime
from .models import Paciente, SolicitacaoVinculo, RegistroLembreteAniversario
from .forms import PacienteForm
from .permissoes import (
    acesso_clinico,
    exigir_pode_analisar_vinculos,
    pacientes_visiveis,
    pode_cadastrar_pacientes,
)
from .busca import pks_com_texto_normalizado
from .whatsapp import link_whatsapp, numero_destinatario, telefone_destinatario
from django.core.exceptions import PermissionDenied
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from auditoria.models import LogAuditoria
from auditoria.services import registrar as registrar_log


# Dados cadastrais auditáveis: identificação, contato e situação.
# Dados clínicos (diagnóstico, alergias, medicamentos, observações e tipo
# sanguíneo) não entram na trilha de auditoria.
CAMPOS_AUDITADOS_PACIENTE = (
    'nome', 'data_nascimento', 'sexo', 'cpf', 'rg',
    'telefone', 'email', 'endereco',
    'rua', 'cep', 'numero', 'complemento', 'bairro', 'cidade', 'estado',
    'nome_responsavel', 'parentesco_responsavel',
    'telefone_responsavel', 'email_responsavel',
    'ativo',
)


def _valor_auditavel_paciente(valor):
    if isinstance(valor, (date, datetime)):
        return valor.isoformat()
    return valor


def _dados_auditaveis_paciente(paciente):
    return {
        campo: _valor_auditavel_paciente(getattr(paciente, campo))
        for campo in CAMPOS_AUDITADOS_PACIENTE
    }


def _campos_alterados_paciente(antes, depois):
    return {
        campo: {'anterior': antes[campo], 'novo': depois[campo]}
        for campo in CAMPOS_AUDITADOS_PACIENTE
        if antes[campo] != depois[campo]
    }


def _registrar_auditoria_paciente(request, acao, paciente, detalhes=None):
    dados = {
        'alvo_id': paciente.pk,
        'alvo_nome': paciente.nome,
        'situacao': 'ativo' if paciente.ativo else 'arquivado',
    }
    if detalhes:
        dados.update(detalhes)
    registrar_log(
        request, acao, usuario=request.user, paciente=paciente, detalhes=dados,
        obrigatorio=True,
    )


@login_required
def sobre_ong(request):
    return render(request, 'pacientes/sobre_ong.html')


@login_required
def dashboard(request):
    hoje = timezone.localdate()
    total_pacientes = pacientes_visiveis(request.user).filter(ativo=True).count()
    aniversariantes = _aniversariantes(request.user, 7)

    ultimos_pacientes = pacientes_visiveis(request.user).filter(ativo=True).order_by('-data_cadastro')[:5]

    context = {
        'total_pacientes': total_pacientes,
        'pode_ver_clinico': acesso_clinico(request.user),
        'total_prontuarios_pacientes': sumario_prontuarios(request.user),
        'meus_prontuarios': sumario_meus_prontuarios(request.user),
        'aniversariantes': aniversariantes,
        'ultimos_pacientes': ultimos_pacientes,
        'hoje': hoje,
    }
    return render(request, 'pacientes/dashboard.html', context)


def _aniversariantes(user, dias):
    if dias <= 0:
        return []
    hoje = timezone.localdate()
    dias_alvo = [hoje + timedelta(days=i) for i in range(dias)]
    por_dia = {(dia.month, dia.day): dia for dia in dias_alvo}
    # Política P-05: 29/02 é comemorado em 28/02 em anos não bissextos.
    for dia in dias_alvo:
        if dia.month == 2 and dia.day == 28 and not calendar.isleap(dia.year):
            por_dia[(2, 29)] = dia

    filtro = Q()
    for mes, dia in por_dia:
        filtro |= Q(data_nascimento__month=mes, data_nascimento__day=dia)

    pacientes = (
        pacientes_visiveis(user)
        .filter(ativo=True)
        .filter(filtro)
        .only('pk', 'nome', 'data_nascimento', 'telefone', 'telefone_responsavel')
    )
    itens = []
    for paciente in pacientes:
        nascimento = paciente.data_nascimento
        dia = por_dia.get((nascimento.month, nascimento.day))
        if dia is not None:
            itens.append({
                'paciente': paciente,
                'data': dia,
                'hoje': dia == hoje,
                'whatsapp': link_whatsapp(paciente),
                'telefone': telefone_destinatario(paciente),
            })
    itens.sort(key=lambda item: (item['data'], item['paciente'].nome))
    if itens:
        enviados = set(RegistroLembreteAniversario.objects.filter(
            paciente__in=[item['paciente'] for item in itens],
            ano__in={item['data'].year for item in itens},
            canal=RegistroLembreteAniversario.CANAL_WHATSAPP,
        ).values_list('paciente_id', 'ano'))
    else:
        enviados = set()
    for item in itens:
        item['registrado'] = (item['paciente'].pk, item['data'].year) in enviados
    return itens


@login_required
def aniversarios(request):
    periodo = request.GET.get('periodo', '7')
    if periodo not in ('7', '30'):
        periodo = '7'
    return render(request, 'pacientes/aniversarios.html', {
        'aniversariantes': _aniversariantes(request.user, int(periodo)),
        'periodo': periodo,
    })


@login_required
@require_POST
def registrar_lembrete(request, pk):
    paciente = get_object_or_404(pacientes_visiveis(request.user), pk=pk, ativo=True)
    numero = numero_destinatario(paciente)
    if not numero:
        messages.error(request, f'{paciente.nome} não possui telefone válido para WhatsApp.')
    else:
        ano = timezone.localdate().year
        try:
            ano_informado = int(request.POST.get('ano') or ano)
            if ano_informado in (ano, ano + 1):
                ano = ano_informado
        except (TypeError, ValueError):
            pass
        _, criado = RegistroLembreteAniversario.objects.get_or_create(
            paciente=paciente,
            ano=ano,
            canal=RegistroLembreteAniversario.CANAL_WHATSAPP,
            defaults={'telefone_usado': numero, 'enviado_por': request.user},
        )
        if criado:
            messages.success(request, f'Lembrete de aniversário de {paciente.nome} registrado.')
        else:
            messages.info(request, f'Lembrete de aniversário de {paciente.nome} já registrado.')

    destino = request.POST.get('next') or reverse('aniversarios')
    if not url_has_allowed_host_and_scheme(
        destino, allowed_hosts={request.get_host()}, require_https=request.is_secure(),
    ):
        destino = reverse('aniversarios')
    return redirect(destino)


def sumario_prontuarios(user):
    if not acesso_clinico(user):
        return None
    from prontuarios.models import Prontuario
    return Prontuario.objects.filter(paciente__in=pacientes_visiveis(user)).count()


def sumario_meus_prontuarios(user):
    """Retorna somente os registros que o profissional autenticado criou."""
    if not acesso_clinico(user):
        return None
    from prontuarios.models import Prontuario
    return Prontuario.objects.filter(
        paciente__in=pacientes_visiveis(user),
        profissional=user,
    ).count()


@login_required
def lista_pacientes(request):
    return _lista_pacientes(request)


@login_required
def todos_pacientes(request):
    if not (request.user.is_profissional() and acesso_clinico(request.user)):
        raise PermissionDenied('Esta lista é destinada aos profissionais de saúde.')
    return _lista_pacientes(request, todos=True)


@login_required
@require_POST
def adicionar_meu_paciente(request, pk):
    if not (request.user.is_profissional() and acesso_clinico(request.user)):
        raise PermissionDenied('Apenas profissionais de saúde podem solicitar acompanhamento de pacientes.')
    paciente = get_object_or_404(Paciente, pk=pk)
    if not paciente.ativo:
        raise PermissionDenied('Não é possível solicitar vínculo com um paciente arquivado.')
    if paciente.profissionais.filter(pk=request.user.pk).exists():
        messages.info(request, 'Este paciente já está entre os seus acompanhamentos.')
    else:
        with transaction.atomic():
            solicitacao, criada = SolicitacaoVinculo.objects.get_or_create(
                paciente=paciente,
                profissional=request.user,
                status=SolicitacaoVinculo.PENDENTE,
            )
            if criada:
                registrar_log(
                    request,
                    LogAuditoria.ACAO_VINCULO_SOLICITADO,
                    usuario=request.user,
                    paciente=paciente,
                    detalhes={'solicitacao_id': solicitacao.pk, 'profissional_id': request.user.pk},
                )
        if criada:
            messages.success(request, 'Solicitação enviada. Aguarde a aprovação administrativa.')
        else:
            messages.info(request, 'Sua solicitação já está aguardando aprovação administrativa.')
    return redirect('todos_pacientes')


@login_required
def solicitacoes_vinculo(request):
    exigir_pode_analisar_vinculos(request.user)
    solicitacoes = SolicitacaoVinculo.objects.filter(
        status=SolicitacaoVinculo.PENDENTE,
    ).select_related('paciente', 'profissional').order_by('solicitado_em')
    return render(request, 'pacientes/solicitacoes_vinculo.html', {'solicitacoes': solicitacoes})


@login_required
@require_POST
def decidir_solicitacao_vinculo(request, pk, decisao):
    exigir_pode_analisar_vinculos(request.user)
    if decisao not in ('aprovar', 'recusar'):
        raise PermissionDenied('Decisão inválida.')

    with transaction.atomic():
        solicitacao = get_object_or_404(
            SolicitacaoVinculo.objects.select_for_update().select_related('paciente', 'profissional'),
            pk=pk,
            status=SolicitacaoVinculo.PENDENTE,
        )
        if decisao == 'aprovar':
            if not solicitacao.paciente.ativo:
                messages.error(request, 'O paciente foi arquivado; esta solicitação não pode ser aprovada.')
                return redirect('solicitacoes_vinculo')
            if (not solicitacao.profissional.is_profissional() or
                    not solicitacao.profissional.ativo or not solicitacao.profissional.is_active):
                messages.error(request, 'O profissional está inativo; esta solicitação não pode ser aprovada.')
                return redirect('solicitacoes_vinculo')
            solicitacao.paciente.profissionais.add(solicitacao.profissional)
            solicitacao.status = SolicitacaoVinculo.APROVADA
            mensagem = f'Vínculo de {solicitacao.profissional.nome_completo} com {solicitacao.paciente.nome} aprovado.'
        else:
            solicitacao.status = SolicitacaoVinculo.RECUSADA
            mensagem = f'Solicitação de {solicitacao.profissional.nome_completo} para {solicitacao.paciente.nome} recusada.'
        solicitacao.decidido_por = request.user
        solicitacao.decidido_em = timezone.now()
        solicitacao.save(update_fields=['status', 'decidido_por', 'decidido_em'])

        registrar_log(
            request,
            LogAuditoria.ACAO_VINCULO_APROVADO if decisao == 'aprovar' else LogAuditoria.ACAO_VINCULO_RECUSADO,
            usuario=request.user,
            paciente=solicitacao.paciente,
            detalhes={'solicitacao_id': solicitacao.pk, 'profissional_id': solicitacao.profissional_id},
        )
    messages.success(request, mensagem)
    return redirect('solicitacoes_vinculo')


def _lista_pacientes(request, todos=False):
    query = request.GET.get('q', '').strip()
    status = request.GET.get('status', 'ativos')
    if status not in ('ativos', 'arquivados'):
        status = 'ativos'
    esta_ativo = status == 'ativos'
    pacientes = (Paciente.objects.all() if todos else pacientes_visiveis(request.user)).filter(ativo=esta_ativo)
    if todos:
        vinculos = Paciente.profissionais.through.objects.filter(paciente_id=OuterRef('pk'), usuario_id=request.user.pk)
        solicitacoes_pendentes = SolicitacaoVinculo.objects.filter(
            paciente_id=OuterRef('pk'),
            profissional_id=request.user.pk,
            status=SolicitacaoVinculo.PENDENTE,
        )
        pacientes = pacientes.annotate(
            acompanhado=Exists(vinculos),
            solicitacao_pendente=Exists(solicitacoes_pendentes),
        ).only('nome', 'data_nascimento', 'sexo', 'foto', 'ativo')

    if query:
        pks_texto = pks_com_texto_normalizado(
            pacientes, query, 'nome', 'cpf', 'nome_responsavel',
            campos_documento=('cpf',),
        )
        filtro = Q(pk__in=pks_texto)
        for formato in ('%d/%m/%Y', '%Y-%m-%d'):
            try:
                filtro |= Q(data_nascimento=datetime.strptime(query, formato).date())
                break
            except ValueError:
                pass
        pacientes = pacientes.filter(filtro)

    pacientes = pacientes.order_by('nome')
    paginator = Paginator(pacientes, 12)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(request, 'pacientes/lista_pacientes.html', {
        'page_obj': page_obj,
        'query': query,
        'status': status,
        'todos': todos,
        'titulo_lista': 'Todos os Pacientes' if todos else ('Meus Pacientes' if request.user.is_profissional() else 'Pacientes'),
        'url_lista': 'todos_pacientes' if todos else 'lista_pacientes',
    })


@login_required
def detalhe_paciente(request, pk):
    paciente = get_object_or_404(pacientes_visiveis(request.user), pk=pk)
    pode_ver_clinico = acesso_clinico(request.user)
    prontuarios = paciente.prontuarios.select_related('profissional').order_by('-data_consulta', '-data_criacao', '-pk') if pode_ver_clinico else paciente.prontuarios.none()
    return render(request, 'pacientes/detalhe_paciente.html', {
        'paciente': paciente,
        'prontuarios': prontuarios,
        'pode_ver_clinico': pode_ver_clinico,
    })


@login_required
def foto_paciente(request, pk):
    paciente = get_object_or_404(pacientes_visiveis(request.user), pk=pk)
    if not paciente.foto or not paciente.foto.storage.exists(paciente.foto.name):
        raise Http404('Foto indisponível.')
    tipo = mimetypes.guess_type(paciente.foto.name)[0] or 'application/octet-stream'
    resposta = FileResponse(paciente.foto.open('rb'), content_type=tipo)
    resposta['X-Content-Type-Options'] = 'nosniff'
    resposta['Cache-Control'] = 'private, no-store'
    return resposta


@login_required
def criar_paciente(request):
    if not pode_cadastrar_pacientes(request.user):
        messages.error(request, 'Você não tem permissão para cadastrar pacientes.')
        return redirect('lista_pacientes')

    form = PacienteForm(request.POST or None, request.FILES or None, user=request.user)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            paciente = form.save()
            _registrar_auditoria_paciente(
                request, LogAuditoria.ACAO_PACIENTE_CRIADO, paciente,
            )
        messages.success(request, f'Paciente "{paciente.nome}" cadastrado com sucesso!')
        return redirect('detalhe_paciente', pk=paciente.pk)

    return render(request, 'pacientes/form_paciente.html', {
        'form': form,
        'titulo': 'Novo Paciente',
        'viacep_ativo': settings.VIACEP_ATIVO,
    })


@login_required
def editar_paciente(request, pk):
    if not request.user.is_admin():
        messages.error(request, 'Apenas administradores podem editar o cadastro de pacientes.')
        return redirect('detalhe_paciente', pk=pk)

    paciente = get_object_or_404(pacientes_visiveis(request.user), pk=pk)
    dados_anteriores = (
        _dados_auditaveis_paciente(paciente) if request.method == 'POST' else None
    )
    form = PacienteForm(request.POST or None, request.FILES or None, instance=paciente, user=request.user)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            paciente = form.save()
            _registrar_auditoria_paciente(
                request,
                LogAuditoria.ACAO_PACIENTE_EDITADO,
                paciente,
                detalhes={
                    'campos_alterados': _campos_alterados_paciente(
                        dados_anteriores, _dados_auditaveis_paciente(paciente),
                    ),
                },
            )
        messages.success(request, f'Cadastro de "{paciente.nome}" atualizado com sucesso!')
        return redirect('detalhe_paciente', pk=paciente.pk)

    return render(request, 'pacientes/form_paciente.html', {
        'form': form,
        'titulo': 'Editar Paciente',
        'paciente': paciente,
        'viacep_ativo': settings.VIACEP_ATIVO,
    })


@login_required
def arquivar_paciente(request, pk):
    if not request.user.is_admin():
        raise PermissionDenied('Apenas administradores podem arquivar pacientes.')

    paciente = get_object_or_404(pacientes_visiveis(request.user), pk=pk)
    if request.method == 'POST':
        nome = paciente.nome
        with transaction.atomic():
            situacao_anterior = 'ativo' if paciente.ativo else 'arquivado'
            paciente.ativo = False
            paciente.save(update_fields=['ativo', 'data_atualizacao'])
            _registrar_auditoria_paciente(
                request,
                LogAuditoria.ACAO_PACIENTE_ARQUIVADO,
                paciente,
                detalhes={'situacao_anterior': situacao_anterior},
            )
        messages.success(request, f'Paciente "{nome}" arquivado. O histórico foi preservado.')
        return redirect('lista_pacientes')

    return render(request, 'pacientes/confirmar_arquivamento.html', {'paciente': paciente})


@login_required
@require_POST
def reativar_paciente(request, pk):
    if not request.user.is_admin():
        raise PermissionDenied('Apenas administradores podem reativar pacientes.')
    paciente = get_object_or_404(pacientes_visiveis(request.user), pk=pk)
    with transaction.atomic():
        situacao_anterior = 'ativo' if paciente.ativo else 'arquivado'
        paciente.ativo = True
        paciente.save(update_fields=['ativo', 'data_atualizacao'])
        _registrar_auditoria_paciente(
            request,
            LogAuditoria.ACAO_PACIENTE_REATIVADO,
            paciente,
            detalhes={'situacao_anterior': situacao_anterior},
        )
    messages.success(request, f'Paciente "{paciente.nome}" reativado.')
    return redirect('detalhe_paciente', pk=pk)

