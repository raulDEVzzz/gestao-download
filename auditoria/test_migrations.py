from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

from .models import LogAuditoria


class PreenchimentoSnapshotsMigrationTests(TransactionTestCase):
    migrate_from = (('auditoria', '0007_alter_logauditoria_acao'),)

    def setUp(self):
        super().setUp()
        self.executor = MigrationExecutor(connection)
        self.executor.migrate(self.migrate_from)
        self.executor.loader.build_graph()
        # O estado precisa combinar a auditoria em 0007 com os modelos atuais
        # de usuários e pacientes usados pelos vínculos dos logs.
        old_apps = self.executor.loader.project_state([
            ('auditoria', '0007_alter_logauditoria_acao'),
            ('usuarios', '0005_tentativaacesso'),
            ('pacientes', '0010_registrolembreteaniversario'),
        ]).apps

        Usuario = old_apps.get_model('usuarios', 'Usuario')
        Paciente = old_apps.get_model('pacientes', 'Paciente')
        LogAuditoriaHistorico = old_apps.get_model('auditoria', 'LogAuditoria')

        self.usuario = Usuario.objects.create(
            username='usuario_migracao',
            first_name='Maria',
            last_name='Migração',
            telefone='',
        )
        self.paciente = Paciente.objects.create(
            nome='Paciente Migração',
            data_nascimento='2010-01-01',
            sexo='F',
        )
        self.log_pk = LogAuditoriaHistorico.objects.create(
            usuario=self.usuario,
            paciente=self.paciente,
            acao='login_sucesso',
            ip='10.0.0.1',
        ).pk

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def _migrate_to_latest_auditoria(self):
        executor = MigrationExecutor(connection)
        destinos = [
            destino for destino in executor.loader.graph.leaf_nodes()
            if destino[0] == 'auditoria'
        ]
        executor.migrate(destinos)
        executor.loader.build_graph()

    def test_migracao_preenche_snapshots_de_logs_existentes(self):
        self._migrate_to_latest_auditoria()

        log = LogAuditoria.objects.get(pk=self.log_pk)
        self.assertEqual(log.usuario_id, self.usuario.pk)
        self.assertEqual(log.usuario_identificador, 'usuario_migracao')
        self.assertEqual(log.usuario_nome, 'Maria Migração')
        self.assertEqual(log.paciente_id, self.paciente.pk)
        self.assertEqual(log.paciente_identificador, str(self.paciente.pk))
        self.assertEqual(log.paciente_nome, 'Paciente Migração')

    def test_migracao_e_reversivel_estruturalmente(self):
        self._migrate_to_latest_auditoria()
        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_from)
        executor.loader.build_graph()

        with connection.cursor() as cursor:
            colunas = {
                coluna.name
                for coluna in connection.introspection.get_table_description(
                    cursor, 'auditoria_logauditoria',
                )
            }
        self.assertNotIn('usuario_identificador', colunas)
        self.assertNotIn('paciente_nome', colunas)
