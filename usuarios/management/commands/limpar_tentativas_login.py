from django.core.management.base import BaseCommand
from usuarios.seguranca import limpar_antigas


class Command(BaseCommand):
    help = 'Remove registros antigos de tentativas de login.'

    def add_arguments(self, parser):
        parser.add_argument('--dias', type=int, default=30)

    def handle(self, *args, **options):
        removidos = limpar_antigas(options['dias'])
        self.stdout.write(f'{removidos} tentativa(s) removida(s).')
