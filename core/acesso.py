import ipaddress
from datetime import datetime
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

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


def _horario_configurado(nome, valor, padrao):
    texto = str(valor).strip() if valor is not None else ''
    if not texto:
        texto = padrao
    try:
        return datetime.strptime(texto, '%H:%M').time()
    except (TypeError, ValueError) as exc:
        raise ImproperlyConfigured(
            f'{nome} deve estar no formato HH:MM (24 horas); '
            f'valor recebido: {valor!r}.'
        ) from exc


def _faixa_horaria():
    inicio = _horario_configurado(
        'ACESSO_HORARIO_INICIO',
        getattr(settings, 'ACESSO_HORARIO_INICIO', HORARIO_INICIO_PADRAO),
        HORARIO_INICIO_PADRAO,
    )
    fim = _horario_configurado(
        'ACESSO_HORARIO_FIM',
        getattr(settings, 'ACESSO_HORARIO_FIM', HORARIO_FIM_PADRAO),
        HORARIO_FIM_PADRAO,
    )
    if inicio >= fim:
        raise ImproperlyConfigured(
            'ACESSO_HORARIO_INICIO deve ser anterior a ACESSO_HORARIO_FIM; '
            'turnos que atravessam a meia-noite não são suportados.'
        )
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
        texto = str(item).strip()
        if not texto:
            continue
        try:
            redes.append(ipaddress.ip_network(texto, strict=False))
        except (TypeError, ValueError) as exc:
            raise ImproperlyConfigured(
                'ACESSO_REDES_PERMITIDAS contém um IP/CIDR inválido: '
                f'{item!r}.'
            ) from exc
    return redes


def validar_configuracao_acesso():
    """Valida horários e redes de acesso no startup.

    Retorna ``(inicio, fim, redes)`` quando a configuração é válida e levanta
    ``ImproperlyConfigured`` quando qualquer valor está malformado ou a faixa
    horária é invertida. Turnos que atravessam a meia-noite não são
    suportados.
    """
    inicio, fim = _faixa_horaria()
    redes = _redes_permitidas()
    return inicio, fim, redes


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
