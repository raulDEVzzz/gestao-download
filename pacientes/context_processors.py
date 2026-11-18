from django.core.cache import cache
from django.db.models import Count, Q

from .models import Paciente
from .permissoes import pacientes_visiveis
from .signals import VERSAO_MENU_CACHE


def totais_menu(request):
    user = request.user
    if not user.is_authenticated or not user.ativo or not user.is_active:
        return {}

    versao = cache.get_or_set(VERSAO_MENU_CACHE, 1, None)
    chave = f'pacientes:menu:{versao}:{user.pk}'
    totais = cache.get(chave)
    if totais is None:
        if user.is_profissional():
            agregado = Paciente.objects.filter(ativo=True).aggregate(
                todos=Count('pk', distinct=True),
                meus=Count('pk', filter=Q(profissionais=user), distinct=True),
            )
            totais = {
                'menu_total_pacientes': agregado['todos'],
                'menu_meus_pacientes': agregado['meus'],
            }
        else:
            totais = {
                'menu_total_pacientes': pacientes_visiveis(user).filter(ativo=True).count(),
            }
        cache.set(chave, totais, 60)
    return totais
