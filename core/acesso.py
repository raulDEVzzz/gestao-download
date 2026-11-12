import ipaddress
from datetime import datetime
from zoneinfo import ZoneInfo

from django.conf import settings

FUSO = ZoneInfo('America/Sao_Paulo')
HORARIO_INICIO_PADRAO = '08:00'
HORARIO_FIM_PADRAO = '18:00'
REDES_PERMITIDAS_PADRAO = [
    '127.0.0.1/32',
    '::1/128',
    '10.0.0.0/8',
    '172.16.0.0/12',
    '192.168.0.0/16',
]


def _local(agora):
    if agora.tzinfo is None:
        return agora.replace(tzinfo=FUSO)
    return agora.astimezone(FUSO)


def _horario(valor, padrao):
    try:
        return datetime.strptime(str(valor).strip(), '%H:%M').time()
    except (TypeError, ValueError):
        return datetime.strptime(padrao, '%H:%M').time()


def _faixa_horaria():
    inicio = _horario(getattr(settings, 'ACESSO_HORARIO_INICIO', HORARIO_INICIO_PADRAO), HORARIO_INICIO_PADRAO)
    fim = _horario(getattr(settings, 'ACESSO_HORARIO_FIM', HORARIO_FIM_PADRAO), HORARIO_FIM_PADRAO)
    if inicio >= fim:
        inicio = _horario(HORARIO_INICIO_PADRAO, HORARIO_INICIO_PADRAO)
        fim = _horario(HORARIO_FIM_PADRAO, HORARIO_FIM_PADRAO)
    return inicio, fim


def faixa_horaria():
    inicio, fim = _faixa_horaria()
    return inicio.strftime('%H:%M'), fim.strftime('%H:%M')


def horario_permitido(agora):
    local = _local(agora)
    if local.weekday() >= 5:
        return False
    inicio, fim = _faixa_horaria()
    return inicio <= local.time() < fim


def _redes_permitidas():
    valor = getattr(settings, 'ACESSO_REDES_PERMITIDAS', REDES_PERMITIDAS_PADRAO)
    if valor is None:
        itens = []
    elif isinstance(valor, str):
        itens = valor.split(',')
    else:
        itens = valor
    redes = []
    for item in itens:
        try:
            redes.append(ipaddress.ip_network(str(item).strip(), strict=False))
        except (TypeError, ValueError):
            continue
    return redes


def ip_permitido(ip):
    endereco_texto = (ip or '').strip()
    if not endereco_texto:
        return False
    try:
        endereco = ipaddress.ip_address(endereco_texto)
    except ValueError:
        return False
    return any(endereco in rede for rede in _redes_permitidas() if rede.version == endereco.version)


def _usuario_ativo(usuario):
    return (
        getattr(usuario, 'is_authenticated', False)
        and getattr(usuario, 'ativo', True)
        and getattr(usuario, 'is_active', True)
    )


def motivos_bloqueio(usuario, ip, agora):
    """Motivos de bloqueio de acesso por perfil e horário.

    O parâmetro ``ip`` é mantido por compatibilidade com os chamadores, mas a
    restrição de acesso não considera mais a rede de origem.
    """
    if not getattr(settings, 'ACESSO_RESTRITO_ATIVO', False):
        return []
    if not _usuario_ativo(usuario):
        return []
    if usuario.is_admin():
        return []
    motivos = []
    if (usuario.is_profissional() or usuario.is_recepcionista()) and not horario_permitido(agora):
        motivos.append('horario')
    return motivos


def acesso_permitido(usuario, ip, agora):
    return not motivos_bloqueio(usuario, ip, agora)
