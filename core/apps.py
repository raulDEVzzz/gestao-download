import logging

from django.apps import AppConfig
from django.conf import settings
from django.contrib.admin.apps import AdminConfig

from core.acesso import validar_configuracao_acesso

logger = logging.getLogger('django.startup')


def registrar_diagnostico_inicial():
    """Registra o backend do banco e alerta sobre restrição de horário inativa."""
    banco = settings.DATABASES.get('default', {})
    logger.info(
        'Banco de dados em uso: %s (nome: %s)',
        banco.get('ENGINE', 'desconhecido'),
        banco.get('NAME', 'desconhecido'),
    )
    if not settings.DEBUG and not settings.ACESSO_RESTRITO_ATIVO:
        logger.warning(
            'ACESSO_RESTRITO_ATIVO=False em produção: a restrição de horário está desativada.'
        )


class CoreConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'core'

    def ready(self):
        validar_configuracao_acesso()
        registrar_diagnostico_inicial()


class GestaoAdminConfig(AdminConfig):
    default_site = 'core.admin_site.GestaoAdminSite'
