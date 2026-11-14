from django.contrib.admin import AdminSite
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.views import REDIRECT_FIELD_NAME, LoginView
from django.core.exceptions import ValidationError
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.utils.translation import gettext as _

from auditoria.models import LogAuditoria
from auditoria.services import registrar as registrar_log
from usuarios import seguranca
from usuarios.models import Usuario


class AdminAuthenticationFormSeguro(AdminAuthenticationForm):
    """Formulário do admin com bloqueio progressivo e validação de ``ativo``."""

    bloqueado = False

    def clean(self):
        bloqueio = seguranca.bloqueio_para_login(
            self.cleaned_data.get('username'),
            seguranca.obter_ip(self.request),
        )
        if bloqueio:
            self.bloqueado = True
            raise ValidationError(
                seguranca.mensagem_bloqueio(bloqueio), code='bloqueado',
            )
        return super().clean()

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not getattr(user, 'ativo', True):
            raise ValidationError(
                self.error_messages['invalid_login'],
                code='invalid_login',
                params={'username': self.username_field.verbose_name},
            )


def _registrar_falha_login(request, username):
    usuario = Usuario.objects.filter(username__iexact=username).first() if username else None
    registrar_log(
        request,
        LogAuditoria.ACAO_LOGIN_FALHA,
        usuario=usuario,
        detalhes={'username': seguranca.identificador_usuario(username)},
        obrigatorio=False,
    )


class AdminLoginSeguroView(LoginView):
    """Login do admin com contador de falhas e auditoria alinhados à aplicação."""

    def form_valid(self, form):
        user = form.get_user()
        seguranca.registrar_sucesso(user, seguranca.obter_ip(self.request))
        resposta = super().form_valid(form)
        registrar_log(
            self.request, LogAuditoria.ACAO_LOGIN_SUCESSO, usuario=user, obrigatorio=False,
        )
        return resposta

    def form_invalid(self, form):
        if not getattr(form, 'bloqueado', False):
            username = (form.data.get('username') or '').strip()
            seguranca.registrar_falhas(
                seguranca.identificador_usuario(username),
                seguranca.obter_ip(self.request),
            )
            _registrar_falha_login(self.request, username)
        return super().form_invalid(form)


class GestaoAdminSite(AdminSite):
    """AdminSite que aplica a mesma política de login da aplicação."""

    def login(self, request, extra_context=None):
        if request.method == 'GET' and self.has_permission(request):
            index_path = reverse('admin:index', current_app=self.name)
            return HttpResponseRedirect(index_path)

        context = {
            **self.each_context(request),
            'title': _('Log in'),
            'subtitle': None,
            'app_path': request.get_full_path(),
            'username': request.user.get_username(),
        }
        if (
            REDIRECT_FIELD_NAME not in request.GET
            and REDIRECT_FIELD_NAME not in request.POST
        ):
            context[REDIRECT_FIELD_NAME] = reverse('admin:index', current_app=self.name)
        context.update(extra_context or {})

        defaults = {
            'extra_context': context,
            'authentication_form': self.login_form or AdminAuthenticationFormSeguro,
            'template_name': self.login_template or 'admin/login.html',
        }
        request.current_app = self.name
        return AdminLoginSeguroView.as_view(**defaults)(request)
