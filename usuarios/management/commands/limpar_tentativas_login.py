from django.core.management.base import BaseCommand, CommandError

from usuarios.seguranca import limpar_antigas


class Command(BaseCommand):
    help = 'Remove registros antigos de tentativas de login.'

    def add_arguments(self, parser):
        parser.add_argument('--dias', type=int, default=30)

    def handle(self, *args, **options):
        dias = options['dias']
        if dias < 1:
            raise CommandError('--dias deve ser um número inteiro maior ou igual a 1.')
        removidos = limpar_antigas(dias)
        self.stdout.write(f'{removidos} tentativa(s) removida(s).')
