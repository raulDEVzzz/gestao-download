import ipaddress
import math
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import TentativaAcesso

MENSAGEM_CREDENCIAIS = 'Usuário ou senha inválidos.'
MENSAGEM_BLOQUEIO = 'Muitas tentativas de login. Tente novamente em {minutos} minuto(s).'
JANELA_OBSERVACAO_PADRAO = 24 * 60 * 60


def _janela_observacao():
    return timedelta(
        seconds=getattr(settings, 'JANELA_OBSERVACAO_FALHAS', JANELA_OBSERVACAO_PADRAO)
    )


def identificador_usuario(username):
    return (username or '').strip().casefold()


def _configuracao_proxies():
    valores = getattr(settings, 'TRUSTED_PROXIES', []) or []
    if isinstance(valores, str):
        valores = valores.split(',')
    enderecos = set()
    redes = []
    for valor in valores:
        texto = str(valor or '').strip()
        if not texto:
            continue
        try:
            enderecos.add(ipaddress.ip_address(texto))
        except ValueError:
            try:
                redes.append(ipaddress.ip_network(texto, strict=False))
            except ValueError:
                continue
    return enderecos, redes


def _proxy_confiavel(endereco, enderecos, redes):
    return endereco in enderecos or any(
        endereco.version == rede.version and endereco in rede
        for rede in redes
    )


def obter_ip(request):
    """Retorna o IP do cliente, ignorando os proxies confiáveis.

    O ``X-Forwarded-For`` é lido da direita para a esquerda: o proxy confiável
    mais próximo deve acrescentar o endereço do cliente ao final da cadeia
    (equivalente a ``$proxy_add_x_forwarded_for``). Endereços listados em
    ``TRUSTED_PROXIES`` (IP ou CIDR) são descartados e o primeiro endereço não
    confiável encontrado é considerado o cliente. Cadeias com entradas
    inválidas ou apenas proxies retornam o ``REMOTE_ADDR`` (fail closed).
    """
    remote_addr = (request.META.get('REMOTE_ADDR') or '').strip()
    if not remote_addr:
        return ''

    enderecos, redes = _configuracao_proxies()
    try:
        remote = ipaddress.ip_address(remote_addr)
    except ValueError:
        return remote_addr
    if not _proxy_confiavel(remote, enderecos, redes):
        return remote_addr

    encaminhado = request.META.get('HTTP_X_FORWARDED_FOR') or ''
    for item in reversed(encaminhado.split(',')):
        texto = item.strip()
        if not texto:
            continue
        try:
            endereco = ipaddress.ip_address(texto)
        except ValueError:
            return remote_addr
        if _proxy_confiavel(endereco, enderecos, redes):
            continue
        return str(endereco)
    return remote_addr


def _limites(escopo):
    if escopo == TentativaAcesso.ESCOPO_USUARIO:
        return getattr(settings, 'LIMITES_BLOQUEIO_USUARIO', [])
    return getattr(settings, 'LIMITES_BLOQUEIO_IP', [])


def _segundos_bloqueio(escopo, falhas):
    segundos = None
    for limite, duracao in _limites(escopo):
        if falhas >= limite:
            segundos = duracao
    return segundos


def registrar_falha(escopo, identificador, agora=None):
    if not identificador:
        return None
    agora = agora or timezone.now()
    with transaction.atomic():
        tentativa, _ = TentativaAcesso.objects.select_for_update().get_or_create(
            escopo=escopo,
            identificador=identificador,
        )
        bloqueio_vigente = bool(
            tentativa.bloqueado_ate and tentativa.bloqueado_ate > agora
        )
        if (
            tentativa.ultima_falha
            and agora - tentativa.ultima_falha > _janela_observacao()
            and not bloqueio_vigente
        ):
            # Falhas fora da janela de observação não podem mais escalar o
            # bloqueio. O contador é zerado, mas um bloqueio vigente nunca é
            # removido por este caminho.
            tentativa.falhas = 0
            tentativa.bloqueado_ate = None
        if tentativa.bloqueado_ate and tentativa.bloqueado_ate <= agora:
            tentativa.bloqueado_ate = None
        tentativa.falhas += 1
        tentativa.ultima_falha = agora
        segundos = _segundos_bloqueio(escopo, tentativa.falhas)
        if segundos:
            tentativa.bloqueado_ate = agora + timedelta(seconds=segundos)
        tentativa.save()
    return tentativa


def registrar_falhas(identificador_usuario_valor, ip, agora=None):
    with transaction.atomic():
        if identificador_usuario_valor:
            registrar_falha(
                TentativaAcesso.ESCOPO_USUARIO,
                identificador_usuario_valor,
                agora=agora,
            )
        if ip:
            registrar_falha(TentativaAcesso.ESCOPO_IP, ip, agora=agora)


def registrar_sucesso(usuario, ip=None):
    """Zera as falhas do usuário e alivia em uma unidade o contador do IP.

    O escopo ``ip`` é compartilhado por todos que acessam pela mesma rede
    (NAT). Zerá-lo no sucesso permitiria que um login válido apagasse o
    histórico de password spraying originado de outras contas. Reduzir uma
    falha devolve ao usuário legítimo o peso da própria tentativa sem anular
    a proteção coletiva.
    """
    with transaction.atomic():
        TentativaAcesso.objects.filter(
            escopo=TentativaAcesso.ESCOPO_USUARIO,
            identificador=identificador_usuario(usuario.username),
        ).update(falhas=0, bloqueado_ate=None)
        if not ip:
            return
        tentativa = TentativaAcesso.objects.select_for_update().filter(
            escopo=TentativaAcesso.ESCOPO_IP,
            identificador=ip,
        ).first()
        if tentativa and tentativa.falhas:
            tentativa.falhas -= 1
            tentativa.save(update_fields=['falhas'])


def bloqueio_ativo(escopo, identificador, agora=None):
    if not identificador:
        return None
    agora = agora or timezone.now()
    tentativa = TentativaAcesso.objects.filter(
        escopo=escopo,
        identificador=identificador,
    ).first()
    if tentativa and tentativa.bloqueado_ate and tentativa.bloqueado_ate > agora:
        return tentativa.bloqueado_ate
    return None


def bloqueio_para_login(username, ip, agora=None):
    bloqueios = [
        bloqueio
        for bloqueio in (
            bloqueio_ativo(TentativaAcesso.ESCOPO_USUARIO, identificador_usuario(username), agora=agora),
            bloqueio_ativo(TentativaAcesso.ESCOPO_IP, ip, agora=agora),
        )
        if bloqueio
    ]
    return max(bloqueios) if bloqueios else None


def mensagem_bloqueio(bloqueado_ate, agora=None):
    agora = agora or timezone.now()
    segundos = max(0, (bloqueado_ate - agora).total_seconds())
    minutos = max(1, math.ceil(segundos / 60))
    return MENSAGEM_BLOQUEIO.format(minutos=minutos)


def limpar_antigas(dias, agora=None):
    if dias < 1:
        raise ValueError('dias deve ser maior ou igual a 1.')
    agora = agora or timezone.now()
    limite = agora - timedelta(days=dias)
    sem_bloqueio_ativo = Q(bloqueado_ate__isnull=True) | Q(bloqueado_ate__lte=agora)
    antigas = TentativaAcesso.objects.filter(
        ultima_falha__lt=limite,
    ).filter(sem_bloqueio_ativo)
    sem_falha_antiga = TentativaAcesso.objects.filter(
        ultima_falha__isnull=True,
        criado_em__lt=limite,
    ).filter(sem_bloqueio_ativo)
    return antigas.delete()[0] + sem_falha_antiga.delete()[0]
