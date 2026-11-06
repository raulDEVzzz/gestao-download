from django.core.exceptions import PermissionDenied
from .models import Paciente


def acesso_clinico(user):
    return user.is_authenticated and user.ativo and user.is_active and (
        user.is_admin() or user.is_profissional())


def pacientes_visiveis(user):
    if not user.is_authenticated or not user.ativo or not user.is_active:
        return Paciente.objects.none()
    if user.is_admin() or user.is_recepcionista():
        return Paciente.objects.all()
    if user.is_profissional():
        return Paciente.objects.filter(profissionais=user)
    return Paciente.objects.none()


def exigir_acesso_clinico(user):
    if not acesso_clinico(user):
        raise PermissionDenied('Acesso clínico restrito.')


def pode_cadastrar_pacientes(user):
    return user.is_authenticated and user.ativo and user.is_active and (
        user.pode_cadastrar_pacientes())


def pode_analisar_vinculos(user):
    return user.is_authenticated and user.ativo and user.is_active and (
        user.pode_analisar_vinculos())


def exigir_pode_analisar_vinculos(user):
    if not pode_analisar_vinculos(user):
        raise PermissionDenied('Acesso restrito à análise de vínculos.')


def pode_gerar_relatorios(user):
    return user.is_authenticated and user.ativo and user.is_active and (
        user.pode_gerar_relatorios())


def exigir_pode_gerar_relatorios(user):
    if not pode_gerar_relatorios(user):
        raise PermissionDenied('Acesso a relatórios restrito.')
