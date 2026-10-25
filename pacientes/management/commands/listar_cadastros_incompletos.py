from django.core.management.base import BaseCommand
from pacientes.models import Paciente
from usuarios.models import Usuario


class Command(BaseCommand):
    help = 'Lista usuários e pacientes com telefone ou parentesco em branco.'

    def handle(self, *args, **options):
        usuarios = [u for u in Usuario.objects.order_by('username') if not (u.telefone or '').strip()]
        pacientes_sem_telefone = [p for p in Paciente.objects.order_by('pk') if not (p.telefone or '').strip()]
        pacientes_sem_parentesco = [
            p for p in Paciente.objects.order_by('pk') if not (p.parentesco_responsavel or '').strip()
        ]

        if usuarios:
            self.stdout.write('Usuários sem telefone:')
            for usuario in usuarios:
                self.stdout.write(f'  - {usuario.username} ({usuario.get_perfil_display()})')
        if pacientes_sem_telefone:
            self.stdout.write('Pacientes sem telefone:')
            for paciente in pacientes_sem_telefone:
                situacao = 'ativo' if paciente.ativo else 'arquivado'
                self.stdout.write(f'  - id {paciente.pk}: {paciente.nome} ({situacao})')
        if pacientes_sem_parentesco:
            self.stdout.write('Pacientes sem parentesco do responsável:')
            for paciente in pacientes_sem_parentesco:
                situacao = 'ativo' if paciente.ativo else 'arquivado'
                self.stdout.write(f'  - id {paciente.pk}: {paciente.nome} ({situacao})')

        total = len(usuarios) + len({p.pk for p in pacientes_sem_telefone + pacientes_sem_parentesco})
        if not total:
            self.stdout.write('Nenhum cadastro incompleto encontrado.')
        else:
            self.stdout.write(f'Total: {total} cadastro(s) incompleto(s).')
