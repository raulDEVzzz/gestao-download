import math
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import TentativaAcesso

MENSAGEM_CREDENCIAIS = 'Usuário ou senha inválidos.'
MENSAGEM_BLOQUEIO = 'Muitas tentativas de login. Tente novamente em {minutos} minuto(s).'


def identificador_usuario(username):
    return (username or '').strip().casefold()


def obter_ip(request):
    remote_addr = (request.META.get('REMOTE_ADDR') or '').strip()
    proxies = getattr(settings, 'TRUSTED_PROXIES', [])
    if remote_addr and remote_addr in proxies:
        encaminhado = (request.META.get('HTTP_X_FORWARDED_FOR') or '').strip()
        if encaminhado:
            return encaminhado.split(',')[0].strip()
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


def registrar_sucesso(usuario):
    TentativaAcesso.objects.filter(
        escopo=TentativaAcesso.ESCOPO_USUARIO,
        identificador=identificador_usuario(usuario.username),
    ).update(falhas=0, bloqueado_ate=None)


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
    agora = agora or timezone.now()
    limite = agora - timedelta(days=dias)
    antigas = TentativaAcesso.objects.filter(ultima_falha__lt=limite)
    sem_falha_antiga = TentativaAcesso.objects.filter(
        ultima_falha__isnull=True,
        criado_em__lt=limite,
    )
    return antigas.delete()[0] + sem_falha_antiga.delete()[0]
