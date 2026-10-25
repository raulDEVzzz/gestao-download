from django.core.exceptions import ValidationError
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


def campo_administrador_invalido(ativo, is_active):
    if not ativo:
        return 'ativo'
    if not is_active:
        return 'is_active'
    return 'perfil'
