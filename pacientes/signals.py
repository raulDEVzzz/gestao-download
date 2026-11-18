from django.core.cache import cache
from django.db.models.signals import m2m_changed, post_delete, post_save
from django.dispatch import receiver

from .models import Paciente

# Chave de versão que invalida os totais do menu em cache. Qualquer alteração
# em paciente ou vínculo incrementa a versão, descartando as entradas antigas.
VERSAO_MENU_CACHE = 'pacientes:menu:versao'


def _invalidar_menu():
    try:
        cache.incr(VERSAO_MENU_CACHE)
    except ValueError:
        cache.set(VERSAO_MENU_CACHE, 1, None)


@receiver([post_save, post_delete], sender=Paciente)
def _invalidar_menu_paciente(**kwargs):
    _invalidar_menu()


@receiver(m2m_changed, sender=Paciente.profissionais.through)
def _invalidar_menu_vinculos(**kwargs):
    _invalidar_menu()
