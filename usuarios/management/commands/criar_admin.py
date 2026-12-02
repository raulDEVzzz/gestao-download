import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = (
        'Cria o administrador a partir de ADMIN_USERNAME/ADMIN_PASSWORD, '
        'sem interação. Idempotente: não altera a senha de um usuário existente '
        'a menos que ADMIN_RESET=1.'
    )

    def handle(self, *args, **options):
        senha = os.getenv('ADMIN_PASSWORD', '')
        if not senha:
            self.stdout.write('ADMIN_PASSWORD não definido; nada a fazer.')
            return

        usuario = os.getenv('ADMIN_USERNAME', '').strip() or 'admin'
        email = os.getenv('ADMIN_EMAIL', '').strip()
        nome = os.getenv('ADMIN_NOME', '').strip()

        Modelo = get_user_model()
        obj, criado = Modelo.objects.get_or_create(
            username=usuario,
            defaults={'email': email, 'perfil': 'admin'},
        )

        if criado:
            obj.set_password(senha)
            obj.is_staff = True
            obj.is_superuser = True
            obj.ativo = True
            if nome:
                obj.first_name = nome
            obj.save()
            self.stdout.write(self.style.SUCCESS(f'Administrador {usuario!r} criado.'))
            return

        if os.getenv('ADMIN_RESET', '').strip() == '1':
            obj.set_password(senha)
            obj.is_staff = True
            obj.is_superuser = True
            obj.ativo = True
            obj.save()
            self.stdout.write(
                self.style.SUCCESS(f'Senha do administrador {usuario!r} redefinida.')
            )
            return

        self.stdout.write(
            f'Usuário {usuario!r} já existe; senha preservada (ADMIN_RESET=1 força).'
        )
