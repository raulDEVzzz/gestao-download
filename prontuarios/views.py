import hashlib
import logging

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404
from django.utils import timezone
from django.urls import reverse
from django.views.decorators.http import require_POST
from .models import AnexoProntuario, Prontuario, VersaoProntuario
from .auditoria import aplicar_retrato, registrar_versao, retrato
from .forms import AnexoProntuarioForm, ProntuarioForm, RestaurarVersaoForm
from pacientes.permissoes import (
    exigir_escrita_prontuarios,
    exigir_leitura_prontuarios,
    pacientes_visiveis,
)
from pacientes.busca import pks_com_texto_normalizado
from auditoria.models import LogAuditoria
from auditoria.services import registrar as registrar_log
from django.core.exceptions import PermissionDenied


logger = logging.getLogger(__name__)


def _formatar_valor(valor):
    if isinstance(valor, list):
        return ', '.join(
            item.get('nome', str(item)) if isinstance(item, dict) else str(item)
            for item in valor
        )
    if valor in (None, ''):
        return '—'
    return valor


def _alteracoes(versao):
    anteriores = versao.dados_anteriores or {}
    novos = versao.dados_novos or {}
    return [
        {
            'campo': campo,
            'antes': _formatar_valor(anteriores.get(campo)),
            'depois': _formatar_valor(novos.get(campo)),
        }
        for campo in dict.fromkeys(list(anteriores) + list(novos))
        if anteriores.get(campo) != novos.get(campo)
    ]


def _campos_alterados(versao):
    anteriores = versao.dados_anteriores or {}
    novos = versao.dados_novos or {}
    return [
        campo
        for campo in dict.fromkeys(list(anteriores) + list(novos))
        if campo != 'Anexos' and anteriores.get(campo) != novos.get(campo)
    ]


def _diferencas_restauracao(prontuario, versao):
    """Diferenças entre o estado atual e o estado guardado na versão."""
    atual = retrato(prontuario)
    alvo = versao.dados_novos or {}
    diferencas = []
    for campo, valor_alvo in alvo.items():
        if campo in ('Paciente (ID)', 'Profissional responsável (ID)'):
            continue
        if atual.get(campo) != valor_alvo:
            diferencas.append({
                'campo': campo,
                'antes': _formatar_valor(atual.get(campo)),
                'depois': _formatar_valor(valor_alvo),
            })
    return diferencas


def prontuarios_visiveis(user):
    """Prontuários dos pacientes visíveis ao usuário.

    Aplica somente o escopo por paciente. A autorização deve ser feita pelo
    chamador com exigir_leitura_prontuarios() ou exigir_escrita_prontuarios().
    """
    return Prontuario.objects.filter(paciente__in=pacientes_visiveis(user))


@login_required
def criar_prontuario(request, paciente_pk):
    exigir_escrita_prontuarios(request.user)
    if not request.user.is_profissional():
        raise PermissionDenied('Apenas profissionais de saúde podem criar registros clínicos.')
    paciente = get_object_or_404(pacientes_visiveis(request.user), pk=paciente_pk)
    if not paciente.ativo:
        raise PermissionDenied('Reative o paciente antes de registrar um novo atendimento.')

    form = ProntuarioForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        prontuario = form.save(commit=False)
        prontuario.paciente = paciente
        prontuario.profissional = request.user
        with transaction.atomic():
            prontuario.save()
            versao = registrar_versao(
                prontuario=prontuario,
                usuario=request.user,
                acao='criacao',
                motivo='Criação do registro clínico.',
            )
            registrar_log(
                request,
                LogAuditoria.ACAO_PRONTUARIO_CRIADO,
                usuario=request.user,
                paciente=paciente,
                detalhes={'prontuario_id': prontuario.pk, 'versao_id': versao.pk},
            )
        messages.success(request, 'Registro clínico salvo com sucesso!')
        return redirect('detalhe_paciente', pk=paciente.pk)

    return render(request, 'prontuarios/form_prontuario.html', {
        'form': form,
        'paciente': paciente,
        'titulo': 'Novo Registro Clínico',
    })


@login_required
def detalhe_prontuario(request, pk):
    exigir_leitura_prontuarios(request.user)
    prontuario = get_object_or_404(prontuarios_visiveis(request.user).select_related('paciente', 'profissional'), pk=pk)
    registrar_log(
        request,
        LogAuditoria.ACAO_PRONTUARIO_VISUALIZADO,
        usuario=request.user,
        paciente=prontuario.paciente,
        detalhes={'prontuario_id': prontuario.pk},
        obrigatorio=False,
    )
    versoes = prontuario.versoes.select_related('alterado_por').order_by('-criado_em', '-pk')
    pagina_versoes = request.GET.get('pagina_versoes')
    versao_param = (request.GET.get('versao') or '').strip()
    if not pagina_versoes and versao_param.isdigit():
        versao_alvo = versoes.filter(pk=versao_param).first()
        if versao_alvo is not None:
            # A versão pode estar em qualquer página; conta as mais recentes
            # para descobrir a página que a contém (10 por página).
            mais_recentes = versoes.filter(
                Q(criado_em__gt=versao_alvo.criado_em)
                | Q(criado_em=versao_alvo.criado_em, pk__gt=versao_alvo.pk)
            ).count()
            pagina_versoes = mais_recentes // 10 + 1

    paginador_versoes = Paginator(versoes, 10)
    page_versoes = paginador_versoes.get_page(pagina_versoes)
    paginador_anexos = Paginator(
        prontuario.anexos.filter(ativo=True)
        .select_related('enviado_por')
        .order_by('-criado_em', '-pk'),
        10,
    )
    page_anexos = paginador_anexos.get_page(request.GET.get('pagina_anexos'))
    return render(request, 'prontuarios/detalhe_prontuario.html', {
        'prontuario': prontuario,
        'page_versoes': page_versoes,
        'page_anexos': page_anexos,
        'total_versoes': paginador_versoes.count,
        'total_anexos': paginador_anexos.count,
        'historico': [
            {'versao': versao, 'alteracoes': _alteracoes(versao)}
            for versao in page_versoes
        ],
        'versao_atual_id': versoes.first().pk if versoes.exists() else None,
        'form': AnexoProntuarioForm(),
    })


@login_required
@require_POST
def upload_anexo(request, pk):
    exigir_escrita_prontuarios(request.user)
    prontuario = get_object_or_404(prontuarios_visiveis(request.user), pk=pk)
    form = AnexoProntuarioForm(request.POST, request.FILES)
    if not form.is_valid():
        for erros in form.errors.values():
            messages.error(request, erros.as_text())
        return redirect('detalhe_prontuario', pk=prontuario.pk)

    arquivo = form.cleaned_data['arquivo']
    hash_sha256 = hashlib.sha256()
    for parte in arquivo.chunks():
        hash_sha256.update(parte)
    arquivo.seek(0)

    anexo = None
    try:
        with transaction.atomic():
            dados_anteriores = retrato(prontuario)
            anexo = form.save(commit=False)
            anexo.prontuario = prontuario
            anexo.enviado_por = request.user
            anexo.nome_original = arquivo.name
            anexo.content_type = form.content_type
            anexo.tamanho = arquivo.size
            anexo.hash_sha256 = hash_sha256.hexdigest()
            anexo.save()
            versao = registrar_versao(
                prontuario=prontuario,
                usuario=request.user,
                acao=VersaoProntuario.ACAO_ANEXO_ADICIONADO,
                motivo=form.cleaned_data['motivo'].strip(),
                dados_anteriores=dados_anteriores,
            )
            registrar_log(
                request,
                LogAuditoria.ACAO_ANEXO_ADICIONADO,
                usuario=request.user,
                paciente=prontuario.paciente,
                detalhes={
                    'prontuario_id': prontuario.pk,
                    'versao_id': versao.pk,
                    'anexo_id': anexo.pk,
                    'nome_original': anexo.nome_original,
                },
            )
    except Exception:
        # O rollback desfaz a linha, mas o arquivo gravado no storage não
        # volta sozinho. A limpeza não pode substituir a exceção original.
        if anexo is not None and anexo.arquivo and anexo.arquivo.name:
            nome_arquivo = anexo.arquivo.name
            try:
                anexo.arquivo.delete(save=False)
            except Exception:
                logger.warning(
                    'Falha ao remover arquivo órfão %s do prontuário %s.',
                    nome_arquivo, prontuario.pk, exc_info=True,
                )
        raise
    messages.success(request, 'Anexo enviado com sucesso!')
    return redirect('detalhe_prontuario', pk=prontuario.pk)


@login_required
def baixar_anexo(request, pk, anexo_pk):
    exigir_leitura_prontuarios(request.user)
    prontuario = get_object_or_404(prontuarios_visiveis(request.user), pk=pk)
    anexo = get_object_or_404(AnexoProntuario, prontuario=prontuario, pk=anexo_pk, ativo=True)
    if not anexo.arquivo.storage.exists(anexo.arquivo.name):
        raise Http404('Arquivo indisponível.')
    registrar_log(
        request,
        LogAuditoria.ACAO_ANEXO_BAIXADO,
        usuario=request.user,
        paciente=prontuario.paciente,
        detalhes={'prontuario_id': prontuario.pk, 'anexo_id': anexo.pk},
    )
    resposta = FileResponse(
        anexo.arquivo.open('rb'),
        as_attachment=True,
        filename=anexo.nome_original,
        content_type=anexo.content_type,
    )
    resposta['X-Content-Type-Options'] = 'nosniff'
    resposta['Cache-Control'] = 'private, no-store'
    return resposta


@login_required
@require_POST
def remover_anexo(request, pk, anexo_pk):
    exigir_escrita_prontuarios(request.user)
    prontuario = get_object_or_404(prontuarios_visiveis(request.user), pk=pk)
    anexo = get_object_or_404(AnexoProntuario, prontuario=prontuario, pk=anexo_pk, ativo=True)
    if not (request.user == anexo.enviado_por or request.user.is_admin()):
        raise PermissionDenied('Você não tem permissão para remover este anexo.')

    with transaction.atomic():
        dados_anteriores = retrato(prontuario)
        anexo.ativo = False
        anexo.removido_em = timezone.now()
        anexo.removido_por = request.user
        anexo.save(update_fields=['ativo', 'removido_em', 'removido_por'])
        versao = registrar_versao(
            prontuario=prontuario,
            usuario=request.user,
            acao=VersaoProntuario.ACAO_ANEXO_REMOVIDO,
            motivo=request.POST.get('motivo', '').strip(),
            dados_anteriores=dados_anteriores,
        )
        registrar_log(
            request,
            LogAuditoria.ACAO_ANEXO_REMOVIDO,
            usuario=request.user,
            paciente=prontuario.paciente,
            detalhes={
                'prontuario_id': prontuario.pk,
                'versao_id': versao.pk,
                'anexo_id': anexo.pk,
                'nome_original': anexo.nome_original,
            },
        )
    messages.success(request, 'Anexo removido com sucesso!')
    return redirect('detalhe_prontuario', pk=prontuario.pk)


@login_required
def editar_prontuario(request, pk):
    exigir_escrita_prontuarios(request.user)
    prontuario = get_object_or_404(prontuarios_visiveis(request.user), pk=pk)

    # Apenas o profissional que criou ou admin pode editar
    if not (request.user == prontuario.profissional or request.user.is_admin()):
        raise PermissionDenied('Você não tem permissão para editar este registro.')

    dados_anteriores = retrato(prontuario) if request.method == 'POST' else None
    form = ProntuarioForm(request.POST or None, instance=prontuario)
    if request.method == 'POST' and form.is_valid():
        if form.campos_alterados:
            with transaction.atomic():
                prontuario = form.save()
                versao = registrar_versao(
                    prontuario=prontuario,
                    usuario=request.user,
                    acao='edicao',
                    motivo=form.cleaned_data['motivo_alteracao'].strip(),
                    dados_anteriores=dados_anteriores,
                )
                registrar_log(
                    request,
                    LogAuditoria.ACAO_PRONTUARIO_EDITADO,
                    usuario=request.user,
                    paciente=prontuario.paciente,
                    detalhes={
                        'prontuario_id': prontuario.pk,
                        'versao_id': versao.pk,
                        'campos_alterados': _campos_alterados(versao),
                    },
                )
            messages.success(request, 'Registro clínico atualizado e auditado com sucesso!')
        else:
            messages.info(request, 'Nenhuma alteração foi identificada no registro clínico.')
        return redirect('detalhe_prontuario', pk=prontuario.pk)

    return render(request, 'prontuarios/form_prontuario.html', {
        'form': form,
        'paciente': prontuario.paciente,
        'prontuario': prontuario,
        'titulo': 'Editar Registro Clínico',
    })


@login_required
def restaurar_versao(request, pk, versao_pk):
    exigir_escrita_prontuarios(request.user)
    prontuario = get_object_or_404(prontuarios_visiveis(request.user), pk=pk)

    # Mesma permissão da edição: apenas o autor do registro ou admin.
    if not (request.user == prontuario.profissional or request.user.is_admin()):
        raise PermissionDenied('Você não tem permissão para restaurar este registro.')
    versao = get_object_or_404(prontuario.versoes, pk=versao_pk)

    if request.method == 'POST':
        form = RestaurarVersaoForm(request.POST)
        if form.is_valid():
            if not _diferencas_restauracao(prontuario, versao):
                messages.info(request, 'Este registro já está no estado desta versão.')
                return redirect('detalhe_prontuario', pk=prontuario.pk)
            motivo = form.cleaned_data['motivo'].strip()
            with transaction.atomic():
                dados_anteriores = retrato(prontuario)
                aplicar_retrato(prontuario, versao.dados_novos, request.user)
                nova_versao = registrar_versao(
                    prontuario=prontuario,
                    usuario=request.user,
                    acao=VersaoProntuario.ACAO_RESTAURACAO,
                    motivo=motivo,
                    dados_anteriores=dados_anteriores,
                )
                registrar_log(
                    request,
                    LogAuditoria.ACAO_PRONTUARIO_RESTAURADO,
                    usuario=request.user,
                    paciente=prontuario.paciente,
                    detalhes={
                        'prontuario_id': prontuario.pk,
                        'versao_id': nova_versao.pk,
                        'restaurado_para_versao_id': versao.pk,
                        'motivo': motivo,
                        'campos_alterados': _campos_alterados(nova_versao),
                    },
                )
            messages.success(
                request,
                'Registro clínico restaurado para a versão selecionada. '
                'A restauração também ficou registrada no histórico.',
            )
            destino = reverse('detalhe_prontuario', args=[prontuario.pk])
            return redirect(f'{destino}#versao-{nova_versao.pk}')
    else:
        form = RestaurarVersaoForm()

    return render(request, 'prontuarios/restaurar_versao.html', {
        'prontuario': prontuario,
        'versao': versao,
        'diferencas': _diferencas_restauracao(prontuario, versao),
        'form': form,
    })


@login_required
def lista_prontuarios(request):
    """Lista os registros visíveis ao usuário, respeitando o escopo por paciente."""
    exigir_leitura_prontuarios(request.user)
    prontuarios = prontuarios_visiveis(request.user).select_related('paciente', 'profissional').order_by('-data_consulta', '-data_criacao', '-pk')

    profissional_id = ''
    if request.user.is_profissional() and not request.user.is_admin():
        prontuarios = prontuarios.filter(profissional=request.user)
    elif request.GET.get('profissional'):
        profissional_id = request.GET['profissional']
        prontuarios = prontuarios.filter(profissional_id=profissional_id) if profissional_id.isascii() and profissional_id.isdigit() else prontuarios.none()

    query = request.GET.get('q', '').strip()
    if query:
        prontuarios = prontuarios.filter(
            pk__in=pks_com_texto_normalizado(prontuarios, query, 'paciente__nome')
        )

    paginator = Paginator(prontuarios, 15)
    page_obj = paginator.get_page(request.GET.get('page'))

    if request.user.is_admin():
        titulo_lista = 'Todos os Registros Clínicos'
    elif request.user.is_profissional():
        titulo_lista = 'Meus Registros Clínicos'
    else:
        titulo_lista = 'Registros Clínicos'

    return render(request, 'prontuarios/lista_prontuarios.html', {
        'page_obj': page_obj, 'query': query, 'profissional_id': profissional_id,
        'titulo_lista': titulo_lista,
    })
