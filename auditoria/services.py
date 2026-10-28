import logging

from usuarios import seguranca

from .models import LogAuditoria

logger = logging.getLogger(__name__)


def registrar(request, acao, usuario=None, paciente=None, detalhes=None):
    try:
        return LogAuditoria.objects.create(
            usuario=usuario,
            acao=acao,
            paciente=paciente,
            detalhes=detalhes or {},
            ip=seguranca.obter_ip(request) if request is not None else '',
        )
    except Exception:
        logger.warning('Falha ao registrar log de auditoria.', exc_info=True)
        return None
