import logging

from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from auditoria.models import LogAuditoria
from auditoria.services import FalhaAuditoriaObrigatoria
from auditoria.services import registrar as registrar_log
from core import acesso

from . import seguranca
from .forms import LoginForm, RedefinirSenhaForm, UsuarioCriacaoForm, UsuarioEdicaoForm
from .models import Usuario
from .regras import validar_ultimo_administrador_com_bloqueio

logger = logging.getLogger(__name__)

CAMPOS_AUDITADOS_USUARIO = (
    'username', 'first_name', 'last_name', 'email', 'perfil',
    'especialidade', 'registro_profissional', 'telefone', 'ativo',
)


def _dados_auditaveis_usuario(usuario):
    return {campo: getattr(usuario, campo) for campo in CAMPOS_AUDITADOS_USUARIO}


def _campos_alterados_usuario(antes, depois):
    return {
        campo: {'anterior': antes[campo], 'novo': depois[campo]}
        for campo in CAMPOS_AUDITADOS_USUARIO
        if antes[campo] != depois[campo]
    }


def _registrar_auditoria_usuario(request, acao, usuario, detalhes=None):
    dados = {
        'alvo_id': usuario.pk,
        'alvo_username': usuario.username,
        'alvo_perfil': usuario.perfil,
        'alvo_superuser': usuario.is_superuser,
        'alvo_ativo': usuario.ativo,
    }
    if detalhes:
        dados.update(detalhes)
    registrar_log(request, acao, usuario=request.user, detalhes=dados)


def _registrar_falha_login(request, username):
    usuario = Usuario.objects.filter(username__iexact=username).first() if username else None
    registrar_log(
        request,
        LogAuditoria.ACAO_LOGIN_FALHA,
        usuario=usuario,
        detalhes={'username': seguranca.identificador_usuario(username)},
        obrigatorio=False,
    )


def login_view(request):
    if request.user.is_authenticated:
        if request.user.deve_trocar_senha:
            return redirect('alterar_senha')
        return redirect('dashboard')

    form = LoginForm(request, data=request.POST or None)
    if request.method == 'POST':
        username = (request.POST.get('username') or '').strip()
        identificador = seguranca.identificador_usuario(username)
        ip = seguranca.obter_ip(request)
        bloqueio = seguranca.bloqueio_para_login(username, ip)
        if bloqueio:
            messages.error(request, seguranca.mensagem_bloqueio(bloqueio))
            return render(request, 'usuarios/login.html', {'form': LoginForm(request, data=request.POST)})

        if form.is_valid():
            user = form.get_user()
            if user.ativo:
                seguranca.registrar_sucesso(user, ip)
                login(request, user)
                registrar_log(
                    request, LogAuditoria.ACAO_LOGIN_SUCESSO, usuario=user, obrigatorio=False,
                )
                if user.deve_trocar_senha:
                    messages.info(request, 'Altere sua senha provisória para continuar.')
                    return redirect('alterar_senha')
                messages.success(request, f'Bem-vindo(a), {user.nome_completo}!')
                destino = request.GET.get('next', '')
                if destino and url_has_allowed_host_and_scheme(destino, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
                    return redirect(destino)
                return redirect('dashboard')
            else:
                seguranca.registrar_falhas(identificador, ip)
                _registrar_falha_login(request, username)
                messages.error(request, seguranca.MENSAGEM_CREDENCIAIS)
        else:
            seguranca.registrar_falhas(identificador, ip)
            _registrar_falha_login(request, username)
            messages.error(request, seguranca.MENSAGEM_CREDENCIAIS)

    return render(request, 'usuarios/login.html', {'form': form})


@login_required
def alterar_senha(request):
    form = PasswordChangeForm(request.user, request.POST or None)
    if request.method == 'POST' and form.is_valid():
        usuario = form.save()
        usuario.deve_trocar_senha = False
        usuario.senha_alterada_em = timezone.now()
        usuario.save(update_fields=['deve_trocar_senha', 'senha_alterada_em'])
        update_session_auth_hash(request, usuario)
        messages.success(request, 'Senha alterada com sucesso.')
        return redirect('dashboard')
    return render(request, 'usuarios/alterar_senha.html', {'form': form})


@login_required
def redefinir_senha(request, pk):
    if not request.user.is_admin():
        raise PermissionDenied('Apenas administradores podem redefinir senhas.')
    usuario = get_object_or_404(Usuario, pk=pk)
    if usuario.is_master() and not request.user.is_master():
        raise PermissionDenied(
            'Apenas usuários master podem redefinir a senha de contas master ou superusuário.'
        )
    form = RedefinirSenhaForm(request.POST or None, usuario=usuario)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            usuario.set_password(form.cleaned_data['nova_senha'])
            usuario.deve_trocar_senha = True
            usuario.senha_alterada_em = timezone.now()
            usuario.save(update_fields=[
                'password', 'deve_trocar_senha', 'senha_alterada_em',
            ])
            registrar_log(
                request,
                LogAuditoria.ACAO_USUARIO_SENHA_REDEFINIDA,
                usuario=request.user,
                detalhes={
                    'alvo_id': usuario.pk,
                    'alvo_username': usuario.username,
                    'alvo_perfil': usuario.perfil,
                    'alvo_superuser': usuario.is_superuser,
                },
            )
        messages.success(request, f'Senha temporária definida para "{usuario.nome_completo}".')
        return redirect('lista_usuarios')
    return render(request, 'usuarios/redefinir_senha.html', {'form': form, 'usuario': usuario})


def acesso_restrito(request):
    motivos = acesso.motivos_bloqueio(request.user, seguranca.obter_ip(request), timezone.now())
    inicio, fim = acesso.faixa_horaria()
    return render(request, 'usuarios/acesso_restrito.html', {
        'motivos': motivos,
        'horario_inicio': inicio,
        'horario_fim': fim,
    }, status=403)


@require_POST
def logout_view(request):
    if request.user.is_authenticated:
        registrar_log(
            request, LogAuditoria.ACAO_LOGOUT, usuario=request.user, obrigatorio=False,
        )
    logout(request)
    messages.info(request, 'Você saiu do sistema.')
    return redirect('login')


@login_required
def lista_usuarios(request):
    if not request.user.is_admin():
        messages.error(request, 'Acesso restrito a administradores.')
        return redirect('dashboard')

    usuarios = Usuario.objects.all().order_by('first_name', 'last_name')
    paginator = Paginator(usuarios, 15)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'usuarios/lista_usuarios.html', {'page_obj': page_obj})


@login_required
def criar_usuario(request):
    if not request.user.is_admin():
        messages.error(request, 'Acesso restrito a administradores.')
        return redirect('dashboard')

    form = UsuarioCriacaoForm(request.POST or None, user=request.user)
    if request.method == 'POST' and form.is_valid():
        try:
            with transaction.atomic():
                usuario = form.save()
                _registrar_auditoria_usuario(
                    request, LogAuditoria.ACAO_USUARIO_CRIADO, usuario,
                )
            messages.success(request, f'Usuário "{usuario.nome_completo}" criado com sucesso!')
            return redirect('lista_usuarios')
        except FalhaAuditoriaObrigatoria:
            raise
        except IntegrityError:
            logger.warning(
                'Nome de usuário duplicado ao criar usuário',
                extra={'username': form.cleaned_data.get('username')},
            )
            form.add_error(
                'username',
                'Este nome de usuário já está cadastrado. Por favor, escolha outro.',
            )
        except Exception:
            logger.exception(
                'Falha inesperada ao criar usuário',
                extra={'username': form.cleaned_data.get('username')},
            )
            raise

    return render(request, 'usuarios/form_usuario.html', {'form': form, 'titulo': 'Novo Usuário'})


@login_required
def editar_usuario(request, pk):
    if not request.user.is_admin():
        messages.error(request, 'Acesso restrito a administradores.')
        return redirect('dashboard')

    usuario = get_object_or_404(Usuario, pk=pk)
    if usuario.is_master() and not request.user.is_master():
        raise PermissionDenied(
            'Apenas usuários master podem editar contas master ou superusuário.'
        )
    form = UsuarioEdicaoForm(request.POST or None, instance=usuario, user=request.user)
    if request.method == 'POST' and form.is_valid():
        try:
            with transaction.atomic():
                validar_ultimo_administrador_com_bloqueio(
                    usuario,
                    form.cleaned_data['perfil'],
                    form.cleaned_data['ativo'],
                )
                antes = _dados_auditaveis_usuario(Usuario.objects.get(pk=usuario.pk))
                form.save()
                depois = _dados_auditaveis_usuario(usuario)
                detalhes = {
                    'campos_alterados': _campos_alterados_usuario(antes, depois),
                }
                if antes['ativo'] != depois['ativo']:
                    if depois['ativo']:
                        acao = LogAuditoria.ACAO_USUARIO_REATIVADO
                        situacao = {'anterior': 'inativo', 'novo': 'ativo'}
                    else:
                        acao = LogAuditoria.ACAO_USUARIO_DESATIVADO
                        situacao = {'anterior': 'ativo', 'novo': 'inativo'}
                    detalhes['situacao'] = situacao
                else:
                    acao = LogAuditoria.ACAO_USUARIO_EDITADO
                _registrar_auditoria_usuario(request, acao, usuario, detalhes)
        except ValidationError as erro:
            campo = 'ativo' if not form.cleaned_data['ativo'] else 'perfil'
            form.add_error(campo, erro)
        else:
            messages.success(request, f'Usuário "{usuario.nome_completo}" atualizado com sucesso!')
            return redirect('lista_usuarios')

    return render(request, 'usuarios/form_usuario.html', {'form': form, 'titulo': 'Editar Usuário', 'usuario': usuario})


@login_required
def perfil_proprio(request):
    usuario = request.user
    return render(request, 'usuarios/perfil.html', {'usuario': usuario})
