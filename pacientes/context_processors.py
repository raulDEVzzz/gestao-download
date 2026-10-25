from django.db.models import Count, Q
from .models import Paciente
from .permissoes import pacientes_visiveis


def totais_menu(request):
    user = request.user
    if not user.is_authenticated or not user.ativo or not user.is_active:
        return {}
    if user.is_profissional():
        totais = Paciente.objects.filter(ativo=True).aggregate(
            todos=Count('pk', distinct=True),
            meus=Count('pk', filter=Q(profissionais=user), distinct=True),
        )
        return {'menu_total_pacientes': totais['todos'], 'menu_meus_pacientes': totais['meus']}
    return {'menu_total_pacientes': pacientes_visiveis(user).filter(ativo=True).count()}
