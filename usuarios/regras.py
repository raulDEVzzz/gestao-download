from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q

from .models import Usuario

MENSAGEM_ULTIMO_ADMIN = (
    'O sistema precisa manter ao menos um administrador ativo. '
    'Altere o perfil ou a situação de outro administrador antes.'
)


def administradores_ativos():
    return Usuario.objects.filter(ativo=True, is_active=True).filter(
        Q(perfil__in=('admin', 'master')) | Q(is_superuser=True)
    )


def _bloquear_administradores_ativos():
    """Trava as linhas de administradores ativos em ordem determinística.

    O ``list`` força a avaliação da queryset; sem isso o ``select_for_update``
    pode não ser aplicado. A ordem por ``pk`` reduz o risco de deadlock entre
    transações concorrentes.
    """
    return list(
        administradores_ativos()
        .select_for_update()
        .order_by('pk')
        .values_list('pk', flat=True)
    )


def validar_ultimo_administrador(usuario, perfil, ativo, is_active, is_superuser=None):
    if not usuario or not usuario.pk:
        return
    if is_superuser is None:
        is_superuser = usuario.is_superuser
    era_admin = usuario.ativo and usuario.is_active and usuario.is_admin()
    continua_admin = ativo and is_active and (
        perfil in ('admin', 'master') or is_superuser
    )
    if (era_admin and not continua_admin and
            not administradores_ativos().exclude(pk=usuario.pk).exists()):
        raise ValidationError(MENSAGEM_ULTIMO_ADMIN)


def validar_ultimo_administrador_com_bloqueio(
    usuario, perfil, ativo, is_active=None, is_superuser=None,
):
    """Valida o último administrador com as linhas travadas.

    Deve ser chamada dentro da transação que salva a alteração, para que o
    bloqueio dure até o commit. O estado atual é relido do banco: o objeto
    recebido pode estar obsoleto (formulário validado antes de outra
    transação alterar o mesmo administrador).

    ``is_active=None`` mantém o valor atual do banco; útil para formulários
    que não expõem esse campo.
    """
    if not usuario or not usuario.pk:
        return
    with transaction.atomic():
        _bloquear_administradores_ativos()
        atual = (
            Usuario.objects.select_for_update()
            .filter(pk=usuario.pk)
            .first()
        )
        if atual is None:
            return
        if is_active is None:
            is_active = atual.is_active
        if is_superuser is None:
            is_superuser = atual.is_superuser
        era_admin = atual.ativo and atual.is_active and atual.is_admin()
        continua_admin = ativo and is_active and (
            perfil in ('admin', 'master') or is_superuser
        )
        if (era_admin and not continua_admin and
                not administradores_ativos().exclude(pk=usuario.pk).exists()):
            raise ValidationError(MENSAGEM_ULTIMO_ADMIN)


def validar_exclusao_administradores(ids):
    """Impede que uma exclusão deixe o sistema sem administrador ativo.

    Deve ser chamada dentro da transação que executa a exclusão, para que o
    bloqueio dure até o commit.
    """
    ids = set(ids)
    if not ids:
        return
    with transaction.atomic():
        _bloquear_administradores_ativos()
        if (administradores_ativos().filter(pk__in=ids).exists() and
                not administradores_ativos().exclude(pk__in=ids).exists()):
            raise ValidationError(MENSAGEM_ULTIMO_ADMIN)


def campo_administrador_invalido(ativo, is_active):
    if not ativo:
        return 'ativo'
    if not is_active:
        return 'is_active'
    return 'perfil'
