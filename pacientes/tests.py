from datetime import date
from io import StringIO
from unittest.mock import patch

from django.core.cache import cache
from django.core.management import call_command
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from auditoria.models import LogAuditoria
from auditoria.services import FalhaAuditoriaObrigatoria
from usuarios.models import Usuario

from .admin import PacienteAdminForm
from .context_processors import totais_menu
from .forms import PacienteForm
from .models import Paciente


class EnderecoTests(TestCase):
    def dados(self, **extras):
        return dict(nome='Paciente teste', data_nascimento='2010-01-01', sexo='F',
                    nome_responsavel='Responsável teste', telefone_responsavel='43999999999',
                    telefone='43999999999', parentesco_responsavel='Mãe',
                    rua='Rua Lapa', numero='s/n', bairro='Centro', cidade='Apucarana',
                    estado='PR', **extras)

    def test_cadastro_e_edicao_preservam_endereco_anterior(self):
        form = PacienteForm(data=self.dados())
        self.assertTrue(form.is_valid(), form.errors)
        paciente = form.save()
        paciente.endereco = 'Texto anterior com complemento e CEP'
        paciente.save()
        dados = self.dados()
        dados['numero'] = '233'
        form = PacienteForm(data=dados, instance=paciente)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        paciente.refresh_from_db()
        self.assertEqual(paciente.numero, '233')
        self.assertEqual(paciente.estado, 'PR')
        self.assertEqual(paciente.endereco, 'Texto anterior com complemento e CEP')
        self.assertNotIn('endereco', form.fields)

    def test_estado_invalido_rejeitado(self):
        dados = self.dados()
        dados['estado'] = 'XX'
        form = PacienteForm(data=dados)
        self.assertFalse(form.is_valid())
        self.assertIn('estado', form.errors)

    def test_cep_salvo_separado_e_normalizado(self):
        form = PacienteForm(data=self.dados(cep='01001000'))
        self.assertTrue(form.is_valid(), form.errors)
        paciente = form.save()
        paciente.refresh_from_db()
        self.assertEqual(paciente.cep, '01001-000')
        self.assertEqual(paciente.rua, 'Rua Lapa')

    def test_cep_invalido_rejeitado(self):
        form = PacienteForm(data=self.dados(cep='123'))
        self.assertFalse(form.is_valid())
        self.assertIn('cep', form.errors)

    def test_nascimento_mesmo_formato_no_cadastro_e_edicao(self):
        dados = self.dados()
        dados['data_nascimento'] = '10/04/2010'
        form = PacienteForm(data=dados)
        self.assertTrue(form.is_valid(), form.errors)
        paciente = form.save()
        edicao = PacienteForm(instance=paciente)
        self.assertIn('value="10/04/2010"', str(edicao['data_nascimento']))
        self.assertIn('placeholder="dd/mm/aaaa"', str(PacienteForm()['data_nascimento']))

    def test_nascimento_invalido_e_futuro_rejeitados(self):
        for nascimento in ['31/02/2010', '01/01/2999']:
            dados = self.dados()
            dados['data_nascimento'] = nascimento
            form = PacienteForm(data=dados)
            self.assertFalse(form.is_valid())
            self.assertIn('data_nascimento', form.errors)

    def test_cpf_valido_com_e_sem_formatacao(self):
        for cpf in ['11144477735', '111.444.777-35', '01234567890']:
            form = PacienteForm(data=self.dados(cpf=cpf))
            self.assertTrue(form.is_valid(), form.errors)
            self.assertRegex(form.cleaned_data['cpf'], r'^[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}$')

    def test_cpf_invalido_rejeitado(self):
        for cpf in ['11144477734', '11144477725', '123', 'abc11144477735', '111.444777-35'] + [str(i) * 11 for i in range(10)]:
            form = PacienteForm(data=self.dados(cpf=cpf))
            self.assertFalse(form.is_valid(), cpf)
            self.assertIn('cpf', form.errors)

    def test_cpf_opcional_e_salvo_normalizado(self):
        form = PacienteForm(data=self.dados(cpf=''))
        self.assertTrue(form.is_valid(), form.errors)
        form = PacienteForm(data=self.dados(cpf='11144477735'))
        self.assertTrue(form.is_valid(), form.errors)
        paciente = form.save()
        paciente.refresh_from_db()
        self.assertEqual(paciente.cpf, '111.444.777-35')


class PacienteAdminFormTests(TestCase):
    def dados(self, **extras):
        dados = dict(
            nome='Paciente Admin',
            data_nascimento='2010-01-01',
            sexo='F',
            telefone='43999999999',
            nome_responsavel='Responsável Admin',
            parentesco_responsavel='Mãe',
            telefone_responsavel='43999999999',
            ativo='on',
        )
        dados.update(extras)
        return dados

    def test_rejeita_cpf_invalido(self):
        form = PacienteAdminForm(data=self.dados(cpf='11144477734'))
        self.assertFalse(form.is_valid())
        self.assertIn('cpf', form.errors)

    def test_rejeita_data_de_nascimento_futura(self):
        form = PacienteAdminForm(data=self.dados(data_nascimento='01/01/2999'))
        self.assertFalse(form.is_valid())
        self.assertIn('data_nascimento', form.errors)

    def test_cpf_vazio_vira_none_e_permite_dois_pacientes(self):
        for nome in ['Paciente sem CPF 1', 'Paciente sem CPF 2']:
            form = PacienteAdminForm(data=self.dados(nome=nome, cpf=''))
            self.assertTrue(form.is_valid(), form.errors)
            self.assertIsNone(form.cleaned_data['cpf'])
            paciente = form.save()
            self.assertIsNone(paciente.cpf)

        self.assertEqual(Paciente.objects.filter(cpf__isnull=True).count(), 2)
        self.assertFalse(Paciente.objects.filter(cpf='').exists())


class PacienteAdminHttpTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.superuser = Usuario.objects.create_superuser(
            username='superadmin_p01', password='SenhaAdmin2026!', perfil='admin',
        )

    def setUp(self):
        self.client.force_login(self.superuser)

    def dados(self, **extras):
        dados = dict(
            nome='Paciente pelo Admin',
            data_nascimento='2010-01-01',
            sexo='F',
            telefone='43999999999',
            nome_responsavel='Responsável Admin',
            parentesco_responsavel='Mãe',
            telefone_responsavel='43999999999',
            ativo='on',
        )
        dados.update(extras)
        return dados

    def test_cadastro_valido_no_admin_funciona(self):
        resposta = self.client.post(
            reverse('admin:pacientes_paciente_add'),
            self.dados(cpf='11144477735'),
        )
        self.assertEqual(resposta.status_code, 302)
        paciente = Paciente.objects.get(nome='Paciente pelo Admin')
        self.assertEqual(paciente.cpf, '111.444.777-35')

    def test_admin_rejeita_cpf_invalido_e_data_futura(self):
        resposta = self.client.post(
            reverse('admin:pacientes_paciente_add'),
            self.dados(nome='CPF inválido', cpf='11144477734'),
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'CPF inválido')
        self.assertFalse(Paciente.objects.filter(nome='CPF inválido').exists())

        resposta = self.client.post(
            reverse('admin:pacientes_paciente_add'),
            self.dados(nome='Data futura', data_nascimento='01/01/2999'),
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'data de nascimento não pode ser uma data futura')
        self.assertFalse(Paciente.objects.filter(nome='Data futura').exists())

    def test_admin_permite_dois_pacientes_sem_cpf(self):
        for nome in ['Sem CPF Admin 1', 'Sem CPF Admin 2']:
            resposta = self.client.post(
                reverse('admin:pacientes_paciente_add'),
                self.dados(nome=nome, cpf=''),
            )
            self.assertEqual(resposta.status_code, 302, nome)

        self.assertEqual(Paciente.objects.filter(cpf__isnull=True).count(), 2)
        self.assertFalse(Paciente.objects.filter(cpf='').exists())


class CadastroObrigatorioTests(TestCase):
    def dados(self, **extras):
        dados = dict(nome='Paciente obrigatório', data_nascimento='2010-01-01', sexo='F',
                     nome_responsavel='Responsável teste', telefone_responsavel='43999999999',
                     telefone='43999999999', parentesco_responsavel='Mãe')
        dados.update(extras)
        return dados

    def test_paciente_exige_telefone_e_parentesco(self):
        for campo in ['telefone', 'parentesco_responsavel']:
            for valor in ['', '   ']:
                dados = self.dados(**{campo: valor})
                form = PacienteForm(data=dados)
                self.assertFalse(form.is_valid(), campo)
                self.assertIn(campo, form.errors)

    def test_telefone_formatado_e_normalizado(self):
        form = PacienteForm(data=self.dados(telefone='43 99999 9999'))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['telefone'], '(43) 99999-9999')
        paciente = form.save()
        paciente.refresh_from_db()
        self.assertEqual(paciente.telefone, '(43) 99999-9999')

    def test_telefone_responsavel_formatado_e_normalizado(self):
        form = PacienteForm(data=self.dados(telefone_responsavel='43 3333 4444'))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['telefone_responsavel'], '(43) 3333-4444')

    def test_telefones_invalidos_rejeitados(self):
        for campo in ['telefone', 'telefone_responsavel']:
            for valor in ['123456789', '123456789012', 'abcdefghij', '43 9999-999']:
                with self.subTest(campo=campo, valor=valor):
                    form = PacienteForm(data=self.dados(**{campo: valor}))
                    self.assertFalse(form.is_valid(), campo)
                    self.assertIn(campo, form.errors)
                    self.assertIn('10 ou 11 números', str(form.errors[campo]))

    def test_comando_lista_cadastros_incompletos_sem_inventar_dados(self):
        incompleto = Usuario.objects.create_user(username='sem_telefone', perfil='admin', telefone='')
        completo = Usuario.objects.create_user(username='com_telefone', perfil='admin', telefone='43999999999')
        paciente = Paciente.objects.create(
            nome='Paciente incompleto', data_nascimento='2010-01-01', sexo='F',
            telefone='', nome_responsavel='Responsável', parentesco_responsavel='',
            telefone_responsavel='43999999999',
        )
        completo_paciente = Paciente.objects.create(
            nome='Paciente completo', data_nascimento='2010-01-01', sexo='F',
            telefone='43999999999', nome_responsavel='Responsável',
            parentesco_responsavel='Mãe', telefone_responsavel='43999999999',
        )
        saida = StringIO()
        call_command('listar_cadastros_incompletos', stdout=saida)
        texto = saida.getvalue()
        self.assertIn(incompleto.username, texto)
        self.assertIn(paciente.nome, texto)
        self.assertNotIn(completo.username, texto)
        self.assertNotIn(completo_paciente.nome, texto)
        incompleto.refresh_from_db()
        paciente.refresh_from_db()
        self.assertEqual(incompleto.telefone, '')
        self.assertEqual(paciente.telefone, '')


class DataNascimentoLocalTests(TestCase):
    def dados(self, **extras):
        dados = {
            'nome': 'Paciente fuso', 'data_nascimento': '01/01/2030', 'sexo': 'F',
            'nome_responsavel': 'Responsável', 'telefone_responsavel': '43999999999',
            'telefone': '43999999999', 'parentesco_responsavel': 'Mãe',
        }
        dados.update(extras)
        return dados

    def test_data_nascimento_usa_data_local(self):
        with patch('django.utils.timezone.localdate', return_value=date(2030, 1, 1)):
            form = PacienteForm(data=self.dados())
            self.assertTrue(form.is_valid(), form.errors)

            futuro = PacienteForm(data=self.dados(data_nascimento='02/01/2030'))
            self.assertFalse(futuro.is_valid())
            self.assertIn('data_nascimento', futuro.errors)


class BuscaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.profissional = Usuario.objects.create_user(
            username='prof_busca', perfil='profissional', telefone='43999999999',
        )
        cls.outro = Usuario.objects.create_user(
            username='outro_busca', perfil='profissional', telefone='43999999999',
        )
        cls.jose = Paciente.objects.create(
            nome='José da Silva', data_nascimento='2010-01-01', sexo='M',
            telefone='43999999999', parentesco_responsavel='Pai',
            nome_responsavel='Conceição Silva', cpf='111.444.777-35',
            telefone_responsavel='43999999999',
        )
        cls.sao = Paciente.objects.create(
            nome='São João', data_nascimento='2011-01-01', sexo='M',
            telefone='43999999999', parentesco_responsavel='Mãe',
            nome_responsavel='Maria São', telefone_responsavel='43999999999',
        )
        cls.maria = Paciente.objects.create(
            nome='Maria Souza', data_nascimento='2012-01-01', sexo='F',
            telefone='43999999999', parentesco_responsavel='Avó',
            nome_responsavel='Ana Souza', telefone_responsavel='43999999999',
        )
        cls.jose.profissionais.add(cls.profissional)
        cls.sao.profissionais.add(cls.profissional)
        cls.maria.profissionais.add(cls.outro)

    def test_busca_ignora_acentos_e_caixa(self):
        self.client.force_login(self.profissional)
        for termo in ['jose', 'JOSÉ']:
            self.assertContains(self.client.get(reverse('lista_pacientes'), {'q': termo}), self.jose.nome)
        self.assertContains(self.client.get(reverse('lista_pacientes'), {'q': 'conceicao'}), self.jose.nome)
        self.assertContains(self.client.get(reverse('lista_pacientes'), {'q': 'SAO'}), self.sao.nome)
        self.assertNotContains(self.client.get(reverse('lista_pacientes'), {'q': 'maria'}), self.jose.nome)

    def test_busca_por_cpf_e_nome_do_responsavel(self):
        self.client.force_login(self.profissional)
        self.assertContains(self.client.get(reverse('lista_pacientes'), {'q': '111.444.777-35'}), self.jose.nome)
        self.assertContains(self.client.get(reverse('lista_pacientes'), {'q': 'conceicao'}), self.jose.nome)

    def test_busca_por_cpf_sem_formatacao(self):
        self.client.force_login(self.profissional)
        self.assertContains(
            self.client.get(reverse('lista_pacientes'), {'q': '11144477735'}),
            self.jose.nome,
        )
        self.assertNotContains(
            self.client.get(reverse('lista_pacientes'), {'q': '11144477735'}),
            self.maria.nome,
        )

    def test_busca_alfanumerica_nao_casa_cpf_so_pelos_digitos(self):
        self.client.force_login(self.profissional)
        sala = Paciente.objects.create(
            nome='Sala 1', data_nascimento='2013-01-01', sexo='F',
            telefone='43999999999', parentesco_responsavel='Mãe',
            nome_responsavel='Responsável Sala',
            telefone_responsavel='43999999999',
        )
        sala.profissionais.add(self.profissional)
        resposta = self.client.get(reverse('lista_pacientes'), {'q': 'Sala 1'})
        nomes = [paciente.nome for paciente in resposta.context['page_obj']]
        self.assertIn(sala.nome, nomes)
        self.assertNotIn(self.jose.nome, nomes)

    def test_busca_respeita_vinculo_do_profissional(self):
        self.client.force_login(self.profissional)
        resposta = self.client.get(reverse('lista_pacientes'), {'q': 'Maria Souza'})
        self.assertNotIn(self.maria, list(resposta.context['page_obj']))
        self.client.force_login(self.outro)
        resposta = self.client.get(reverse('lista_pacientes'), {'q': 'José da Silva'})
        self.assertNotIn(self.jose, list(resposta.context['page_obj']))
        self.assertContains(self.client.get(reverse('lista_pacientes'), {'q': 'Maria Souza'}), self.maria.nome)

    def test_busca_so_com_espacos_devolve_lista_normal(self):
        self.client.force_login(self.profissional)
        sem_busca = self.client.get(reverse('lista_pacientes'))
        com_espacos = self.client.get(reverse('lista_pacientes'), {'q': '   '})
        self.assertEqual(com_espacos.context['query'], '')
        self.assertEqual(
            [paciente.pk for paciente in com_espacos.context['page_obj']],
            [paciente.pk for paciente in sem_busca.context['page_obj']],
        )

    def test_busca_remove_espacos_das_bordas(self):
        self.client.force_login(self.profissional)
        resposta = self.client.get(reverse('lista_pacientes'), {'q': '  José  '})
        self.assertEqual(resposta.context['query'], 'José')
        self.assertContains(resposta, self.jose.nome)
        self.assertNotContains(resposta, self.sao.nome)


class ViaCepTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(
            username='admin_viacep', password='SenhaAdmin2026!', perfil='admin',
            telefone='43999999999',
        )

    def setUp(self):
        self.client.force_login(self.admin)

    @override_settings(VIACEP_ATIVO=False)
    def test_desativado_nao_expoe_url_do_viacep(self):
        resposta = self.client.get(reverse('criar_paciente'))
        self.assertEqual(resposta.status_code, 200)
        self.assertFalse(resposta.context['viacep_ativo'])
        self.assertNotContains(resposta, 'viacep.com.br')
        self.assertNotContains(resposta, 'buscar-cep')

    @override_settings(VIACEP_ATIVO=True)
    def test_ativado_expoe_url_do_viacep(self):
        resposta = self.client.get(reverse('criar_paciente'))
        self.assertEqual(resposta.status_code, 200)
        self.assertTrue(resposta.context['viacep_ativo'])
        self.assertContains(resposta, 'https://viacep.com.br/ws/')


class AuditoriaPacienteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(
            username='admin_auditoria_paciente', perfil='admin', telefone='43999999999',
        )
        cls.paciente = Paciente.objects.create(
            nome='Paciente auditado',
            data_nascimento='2010-01-01',
            sexo='F',
            telefone='(43) 99999-9999',
            email='paciente@example.com',
            cep='01001-000',
            rua='Rua Lapa',
            numero='s/n',
            bairro='Centro',
            cidade='Apucarana',
            estado='PR',
            nome_responsavel='Responsável teste',
            parentesco_responsavel='Mãe',
            telefone_responsavel='(43) 99999-9999',
            email_responsavel='responsavel@example.com',
            diagnostico='DIAGNOSTICO_ORIGINAL',
            alergias='ALERGIA_ORIGINAL',
            medicamentos='MEDICAMENTO_ORIGINAL',
            observacoes='OBSERVACAO_ORIGINAL',
            tipo_sanguineo='O+',
        )

    def dados(self, **extras):
        dados = dict(
            nome='Paciente auditado',
            data_nascimento='2010-01-01',
            sexo='F',
            cpf='',
            rg='',
            telefone='(43) 99999-9999',
            email='paciente@example.com',
            rua='Rua Lapa',
            cep='01001-000',
            numero='s/n',
            complemento='',
            bairro='Centro',
            cidade='Apucarana',
            estado='PR',
            nome_responsavel='Responsável teste',
            parentesco_responsavel='Mãe',
            telefone_responsavel='(43) 99999-9999',
            email_responsavel='responsavel@example.com',
            diagnostico='DIAGNOSTICO_ORIGINAL',
            alergias='ALERGIA_ORIGINAL',
            medicamentos='MEDICAMENTO_ORIGINAL',
            observacoes='OBSERVACAO_ORIGINAL',
            tipo_sanguineo='O+',
        )
        dados.update(extras)
        return dados

    def test_criacao_registra_autor_alvo_e_situacao(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(
            reverse('criar_paciente'),
            self.dados(nome='Paciente criado', diagnostico='DIAGNOSTICO_SENSIVEL'),
        )
        criado = Paciente.objects.get(nome='Paciente criado')
        self.assertRedirects(resposta, reverse('detalhe_paciente', args=[criado.pk]))
        self.assertEqual(LogAuditoria.objects.count(), 1)
        log = LogAuditoria.objects.get()
        self.assertEqual(log.acao, LogAuditoria.ACAO_PACIENTE_CRIADO)
        self.assertEqual(log.usuario, self.admin)
        self.assertEqual(log.paciente, criado)
        self.assertEqual(log.detalhes['alvo_id'], criado.pk)
        self.assertEqual(log.detalhes['alvo_nome'], criado.nome)
        self.assertEqual(log.detalhes['situacao'], 'ativo')
        self.assertNotIn('DIAGNOSTICO_SENSIVEL', str(log.detalhes))

    def test_edicao_registra_somente_campos_cadastrais_alterados(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(
            reverse('editar_paciente', args=[self.paciente.pk]),
            self.dados(
                nome='Paciente editado',
                telefone='(43) 97777-7777',
                cpf='11144477735',
                diagnostico='DIAGNOSTICO_NOVO',
                observacoes='OBSERVACAO_NOVA',
            ),
        )
        self.assertRedirects(resposta, reverse('detalhe_paciente', args=[self.paciente.pk]))
        self.assertEqual(LogAuditoria.objects.count(), 1)
        log = LogAuditoria.objects.get()
        self.assertEqual(log.acao, LogAuditoria.ACAO_PACIENTE_EDITADO)
        self.assertEqual(log.usuario, self.admin)
        self.assertEqual(log.paciente, self.paciente)
        self.assertEqual(
            log.detalhes['campos_alterados'],
            {
                'nome': {'anterior': 'Paciente auditado', 'novo': 'Paciente editado'},
                'cpf': {'anterior': None, 'novo': '111.444.777-35'},
                'telefone': {
                    'anterior': '(43) 99999-9999',
                    'novo': '(43) 97777-7777',
                },
            },
        )
        self.assertNotIn('DIAGNOSTICO_NOVO', str(log.detalhes))
        self.assertNotIn('OBSERVACAO_NOVA', str(log.detalhes))

    def test_edicao_sem_mudancas_registra_um_unico_evento(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(
            reverse('editar_paciente', args=[self.paciente.pk]),
            self.dados(),
        )
        self.assertRedirects(resposta, reverse('detalhe_paciente', args=[self.paciente.pk]))
        self.assertEqual(LogAuditoria.objects.count(), 1)
        log = LogAuditoria.objects.get()
        self.assertEqual(log.acao, LogAuditoria.ACAO_PACIENTE_EDITADO)
        self.assertEqual(log.detalhes['campos_alterados'], {})

    def test_arquivamento_registra_situacao(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(reverse('arquivar_paciente', args=[self.paciente.pk]))
        self.assertRedirects(resposta, reverse('lista_pacientes'))
        self.paciente.refresh_from_db()
        self.assertFalse(self.paciente.ativo)
        self.assertEqual(LogAuditoria.objects.count(), 1)
        log = LogAuditoria.objects.get()
        self.assertEqual(log.acao, LogAuditoria.ACAO_PACIENTE_ARQUIVADO)
        self.assertEqual(log.usuario, self.admin)
        self.assertEqual(log.paciente, self.paciente)
        self.assertEqual(log.detalhes['situacao'], 'arquivado')
        self.assertEqual(log.detalhes['situacao_anterior'], 'ativo')

    def test_reativacao_registra_situacao(self):
        self.paciente.ativo = False
        self.paciente.save(update_fields=['ativo'])
        self.client.force_login(self.admin)
        resposta = self.client.post(reverse('reativar_paciente', args=[self.paciente.pk]))
        self.assertRedirects(resposta, reverse('detalhe_paciente', args=[self.paciente.pk]))
        self.paciente.refresh_from_db()
        self.assertTrue(self.paciente.ativo)
        self.assertEqual(LogAuditoria.objects.count(), 1)
        log = LogAuditoria.objects.get()
        self.assertEqual(log.acao, LogAuditoria.ACAO_PACIENTE_REATIVADO)
        self.assertEqual(log.usuario, self.admin)
        self.assertEqual(log.paciente, self.paciente)
        self.assertEqual(log.detalhes['situacao'], 'ativo')
        self.assertEqual(log.detalhes['situacao_anterior'], 'arquivado')

    def test_falha_na_auditoria_reverte_criacao(self):
        self.client.force_login(self.admin)
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.client.post(
                        reverse('criar_paciente'),
                        self.dados(nome='Paciente nao persistido'),
                    )
        self.assertFalse(Paciente.objects.filter(nome='Paciente nao persistido').exists())
        self.assertFalse(LogAuditoria.objects.exists())

    def test_falha_na_auditoria_reverte_edicao(self):
        self.client.force_login(self.admin)
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.client.post(
                        reverse('editar_paciente', args=[self.paciente.pk]),
                        self.dados(nome='Nome nao persistido'),
                    )
        self.paciente.refresh_from_db()
        self.assertEqual(self.paciente.nome, 'Paciente auditado')
        self.assertFalse(LogAuditoria.objects.exists())

    def test_falha_na_auditoria_reverte_arquivamento(self):
        self.client.force_login(self.admin)
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.client.post(
                        reverse('arquivar_paciente', args=[self.paciente.pk]),
                    )
        self.paciente.refresh_from_db()
        self.assertTrue(self.paciente.ativo)
        self.assertFalse(LogAuditoria.objects.exists())

    def test_falha_na_auditoria_reverte_reativacao(self):
        self.paciente.ativo = False
        self.paciente.save(update_fields=['ativo'])
        self.client.force_login(self.admin)
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.client.post(
                        reverse('reativar_paciente', args=[self.paciente.pk]),
                    )
        self.paciente.refresh_from_db()
        self.assertFalse(self.paciente.ativo)
        self.assertFalse(LogAuditoria.objects.exists())


class TotaisMenuTests(TestCase):
    def test_criacao_de_paciente_invalida_cache_do_menu(self):
        cache.clear()
        admin = Usuario.objects.create_user(
            username='menu_admin', perfil='admin', telefone='43999999999',
        )
        request = RequestFactory().get('/')
        request.user = admin
        self.assertEqual(totais_menu(request)['menu_total_pacientes'], 0)

        form = PacienteForm(data={
            'nome': 'Paciente do Menu',
            'data_nascimento': '2010-01-01',
            'sexo': 'F',
            'nome_responsavel': 'Responsável do Menu',
            'telefone_responsavel': '43999999999',
            'telefone': '43999999999',
            'parentesco_responsavel': 'Mãe',
            'rua': 'Rua Lapa',
            'numero': 's/n',
            'bairro': 'Centro',
            'cidade': 'Apucarana',
            'estado': 'PR',
        })
        self.assertTrue(form.is_valid(), form.errors)
        form.save()

        self.assertEqual(totais_menu(request)['menu_total_pacientes'], 1)
