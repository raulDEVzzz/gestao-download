from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db.models import Q

from pacientes.models import Paciente, RegistroLembreteAniversario, SolicitacaoVinculo


class Command(BaseCommand):
    help = (
        'Reabre os dados de demonstração usados uma única vez: vínculo Helena/bruno, '
        'lembrete de aniversário da Sofia e pacientes de teste.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Mostra o que seria alterado, sem gravar nada.',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        Usuario = get_user_model()

        self.stdout.write('=== Reset dos dados de demonstração ===')
        if dry_run:
            self.stdout.write('[dry-run] Nada será gravado.')

        # 1. Solicitação de vínculo Helena -> bruno.fisio
        helena = Paciente.objects.filter(nome='Helena Oliveira Lima').first()
        bruno = Usuario.objects.filter(username='bruno.fisio').first()

        if helena and bruno:
            if helena.profissionais.filter(pk=bruno.pk).exists():
                if not dry_run:
                    helena.profissionais.remove(bruno)
                self.stdout.write('- Vínculo bruno.fisio x Helena removido.')
            else:
                self.stdout.write('- Vínculo bruno.fisio x Helena já estava ausente.')

            solicitacao = (
                SolicitacaoVinculo.objects
                .filter(paciente=helena, profissional=bruno)
                .order_by('-pk')
                .first()
            )
            if solicitacao:
                if not dry_run:
                    solicitacao.status = SolicitacaoVinculo.PENDENTE
                    solicitacao.decidido_por = None
                    solicitacao.decidido_em = None
                    solicitacao.save()
                self.stdout.write('- Solicitação Helena/bruno reaberta como pendente.')
            else:
                if not dry_run:
                    SolicitacaoVinculo.objects.create(paciente=helena, profissional=bruno)
                self.stdout.write('- Solicitação Helena/bruno criada como pendente.')
        else:
            self.stdout.write('- Helena ou bruno.fisio não encontrados; nada feito no vínculo.')

        # 2. Lembrete de aniversário da Sofia em 2026
        lembretes = RegistroLembreteAniversario.objects.filter(
            paciente__nome='Sofia Almeida Nunes', ano=2026,
        )
        quantidade = lembretes.count()
        if quantidade:
            if not dry_run:
                lembretes.delete()
            self.stdout.write(f'- Lembrete de aniversário da Sofia removido ({quantidade} registro(s)).')
        else:
            self.stdout.write('- Nenhum lembrete da Sofia para remover.')

        # 3. Pacientes de teste criados no ensaio
        testes = Paciente.objects.filter(
            Q(nome__istartswith='Teste') | Q(nome__istartswith='Paciente Demonstra'),
        )
        arquivados = 0
        for paciente in testes:
            if paciente.ativo:
                if not dry_run:
                    paciente.ativo = False
                    paciente.save(update_fields=['ativo'])
                arquivados += 1
                self.stdout.write(f'- Paciente de teste arquivado: {paciente.nome}')
        if not arquivados:
            self.stdout.write('- Nenhum paciente de teste ativo para arquivar.')

        self.stdout.write('=== Fim do reset ===')
