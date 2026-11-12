import logging

from django.db import transaction

from usuarios import seguranca

from .models import LogAuditoria

logger = logging.getLogger(__name__)


class FalhaAuditoriaObrigatoria(Exception):
    """Falha ao persistir um evento de auditoria obrigatório."""


def registrar(request, acao, usuario=None, paciente=None, detalhes=None, obrigatorio=True):
    """Registra um evento de auditoria.

    Com ``obrigatorio=True`` (padrão), a falha é registrada em nível ERROR e
    propagada para reverter a transação da operação principal. Use
    ``obrigatorio=False`` somente em eventos de leitura/sessão, nos quais a
    indisponibilidade da auditoria não deve bloquear a operação; nesse caso a
    falha continua sendo registrada de forma identificável.
    """
    ip = ''
    try:
        if request is not None:
            ip = seguranca.obter_ip(request)
        with transaction.atomic():
            return LogAuditoria.objects.create(
                usuario=usuario,
                acao=acao,
                paciente=paciente,
                detalhes=detalhes or {},
                ip=ip,
            )
    except Exception as exc:
        logger.exception(
            'Falha ao registrar log de auditoria. acao=%s usuario_id=%s paciente_id=%s '
            'ip=%s obrigatorio=%s',
            acao,
            getattr(usuario, 'pk', None),
            getattr(paciente, 'pk', None),
            ip or '-',
            obrigatorio,
        )
        if obrigatorio:
            raise FalhaAuditoriaObrigatoria(
                f'Não foi possível registrar a auditoria da ação "{acao}".'
            ) from exc
        return None
