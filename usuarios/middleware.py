from django.contrib.auth import logout
from django.conf import settings
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone

from core import acesso
from . import seguranca


class UsuarioAtivoMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated and (not request.user.ativo or not request.user.is_active):
            logout(request)
            return redirect('login')
        return self.get_response(request)


class SenhaProvisoriaMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated and getattr(request.user, 'deve_trocar_senha', False):
            caminho = request.path_info
            permitidos = {
                reverse('alterar_senha'),
                reverse('logout'),
                reverse('login'),
            }
            if (caminho not in permitidos and
                    not (settings.STATIC_URL and caminho.startswith(settings.STATIC_URL)) and
                    not (settings.MEDIA_URL and caminho.startswith(settings.MEDIA_URL))):
                return redirect('alterar_senha')
        return self.get_response(request)


class RestricaoAcessoMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if self._caminho_liberado(request):
            return self.get_response(request)
        usuario = request.user
        if usuario.is_authenticated and getattr(usuario, 'ativo', False) and usuario.is_active:
            ip = seguranca.obter_ip(request)
            motivos = acesso.motivos_bloqueio(usuario, ip, timezone.now())
            if motivos:
                inicio, fim = acesso.faixa_horaria()
                return render(request, 'usuarios/acesso_restrito.html', {
                    'motivos': motivos,
                    'horario_inicio': inicio,
                    'horario_fim': fim,
                }, status=403)
        return self.get_response(request)

    def _caminho_liberado(self, request):
        caminho = request.path_info
        liberados = {reverse('login'), reverse('logout'), reverse('acesso_restrito')}
        if caminho in liberados:
            return True
        return bool(settings.STATIC_URL and caminho.startswith(settings.STATIC_URL))
