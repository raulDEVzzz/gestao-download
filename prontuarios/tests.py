from datetime import date
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from usuarios.models import Usuario
from pacientes.models import Paciente, SolicitacaoVinculo
from .forms import ProntuarioForm
from .models import Prontuario


class PermissoesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(username='admin_teste', perfil='admin')
        cls.recepcao = Usuario.objects.create_user(username='recepcao_teste', perfil='recepcionista')
        cls.autor = Usuario.objects.create_user(username='autor_teste', perfil='profissional')
        cls.colega = Usuario.objects.create_user(username='colega_teste', perfil='profissional')
        cls.fora = Usuario.objects.create_user(username='fora_teste', perfil='profissional')
        cls.paciente = Paciente.objects.create(nome='Paciente vinculado', data_nascimento='2010-01-01', sexo='F', nome_responsavel='Responsavel', telefone_responsavel='123', diagnostico='DIAGNOSTICO_SIGILOSO', alergias='ALERGIA_SIGILOSA', medicamentos='MEDICAMENTO_SIGILOSO')
        cls.paciente.profissionais.add(cls.autor, cls.colega)
        cls.registro = Prontuario.objects.create(paciente=cls.paciente, profissional=cls.autor, data_consulta='2026-01-01', evolucao='EVOLUCAO_SIGILOSA')

    def dados_registro(self):
        return dict(tipo_consulta='retorno', data_consulta='2026-01-01', evolucao='Novo registro', motivo_alteracao='Correção do registro clínico.')

    def rotas(self):
        return [('detalhe_prontuario', {'pk': self.registro.pk}), ('editar_prontuario', {'pk': self.registro.pk}), ('criar_prontuario', {'paciente_pk': self.paciente.pk})]

    def test_recepcao_bloqueada_na_escrita_e_sem_conteudo_clinico_no_cadastro(self):
        self.client.force_login(self.recepcao)
        rotas_escrita = [
            ('editar_prontuario', {'pk': self.registro.pk}),
            ('criar_prontuario', {'paciente_pk': self.paciente.pk}),
        ]
        for nome, kwargs in rotas_escrita:
            for method in [self.client.get, self.client.post]:
                self.assertEqual(method(reverse(nome, kwargs=kwargs), self.dados_registro()).status_code, 403)
        self.assertEqual(Prontuario.objects.count(), 1)
        response = self.client.get(reverse('detalhe_paciente', args=[self.paciente.pk]))
        for segredo in ['DIAGNOSTICO_SIGILOSO', 'ALERGIA_SIGILOSA', 'MEDICAMENTO_SIGILOSO', 'EVOLUCAO_SIGILOSA']:
            self.assertNotContains(response, segredo)

    def test_sem_vinculo_nao_acessa_urls_nem_listas(self):
        self.client.force_login(self.fora)
        for nome, kwargs in self.rotas() + [('detalhe_paciente', {'pk': self.paciente.pk})]:
            for method in [self.client.get, self.client.post]:
                self.assertEqual(method(reverse(nome, kwargs=kwargs), self.dados_registro()).status_code, 404)
        for nome in ['lista_pacientes', 'dashboard', 'lista_prontuarios']:
            self.assertNotContains(self.client.get(reverse(nome)), self.paciente.nome)

    def test_equipe_consulta_mas_nao_edita_outro_autor(self):
        self.client.force_login(self.colega)
        self.assertContains(self.client.get(reverse('detalhe_prontuario', args=[self.registro.pk])), 'EVOLUCAO_SIGILOSA')
        self.assertEqual(self.client.post(reverse('editar_prontuario', args=[self.registro.pk]), self.dados_registro()).status_code, 403)
        self.assertEqual(self.client.post(reverse('criar_prontuario', args=[self.paciente.pk]), self.dados_registro()).status_code, 302)
        self.assertTrue(Prontuario.objects.filter(profissional=self.colega, evolucao='Novo registro').exists())

    def test_lista_profissional_mostra_so_autoria_historico_paciente_mostra_equipe(self):
        proprio = Prontuario.objects.create(paciente=self.paciente, profissional=self.colega, data_consulta='2026-01-02', evolucao='REGISTRO_PROPRIO')
        self.client.force_login(self.colega)
        for params in [{}, {'profissional': self.autor.pk}, {'q': 'vinculado'}]:
            response = self.client.get(reverse('lista_prontuarios'), params)
            self.assertEqual(list(response.context['page_obj']), [proprio])
            self.assertContains(response, 'Meus Registros Clínicos')
            self.assertNotContains(response, 'EVOLUCAO_SIGILOSA')
        self.assertContains(self.client.get(reverse('detalhe_paciente', args=[self.paciente.pk])), 'EVOLUCAO_SIGILOSA')
        self.paciente.profissionais.remove(self.colega)
        self.assertNotContains(self.client.get(reverse('lista_prontuarios')), 'REGISTRO_PROPRIO')

    def test_busca_nome_paciente_e_paginacao_dos_registros(self):
        Prontuario.objects.bulk_create([Prontuario(paciente=self.paciente, profissional=self.autor, data_consulta='2026-01-02', evolucao=f'Registro {i}') for i in range(16)])
        outro = Paciente.objects.create(nome='Outra pessoa', data_nascimento='2010-01-01', sexo='F')
        outro.profissionais.add(self.autor)
        Prontuario.objects.create(paciente=outro, profissional=self.autor, data_consulta='2026-01-03', evolucao='NAO_CORRESPONDE')
        self.client.force_login(self.autor)
        response = self.client.get(reverse('lista_prontuarios'), {'q': 'VINCULADO'})
        self.assertEqual(response.context['page_obj'].paginator.count, 17)
        self.assertNotContains(response, 'NAO_CORRESPONDE')
        self.assertContains(response, 'q=VINCULADO')
        response = self.client.get(reverse('lista_prontuarios'), {'q': 'VINCULADO', 'page': 2})
        self.assertEqual(len(response.context['page_obj']), 2)
        self.assertContains(self.client.get(reverse('lista_prontuarios'), {'q': 'Inexistente'}), 'Nenhum registro clínico encontrado.')

    def test_busca_prontuario_ignora_acentos_e_caixa(self):
        acentuado = Paciente.objects.create(
            nome='José Conceição', data_nascimento='2010-01-01', sexo='M',
            telefone='43999999999', parentesco_responsavel='Mãe',
            nome_responsavel='Responsável', telefone_responsavel='43999999999',
        )
        acentuado.profissionais.add(self.autor)
        Prontuario.objects.create(paciente=acentuado, profissional=self.autor, data_consulta='2026-01-04', evolucao='REGISTRO_ACENTUADO')
        self.client.force_login(self.autor)
        for termo in ['jose', 'JOSÉ', 'conceicao']:
            self.assertContains(self.client.get(reverse('lista_prontuarios'), {'q': termo}), 'REGISTRO_ACENTUADO')

    def test_admin_lista_registros_de_todos_e_busca(self):
        Prontuario.objects.create(paciente=self.paciente, profissional=self.colega, data_consulta='2026-01-02', evolucao='REGISTRO_COLEGA')
        self.client.force_login(self.admin)
        response = self.client.get(reverse('lista_prontuarios'), {'q': 'vinculado'})
        self.assertEqual(response.context['page_obj'].paginator.count, 2)
        self.assertContains(response, 'Todos os Registros Clínicos')
        self.assertEqual(self.client.get(reverse('lista_prontuarios'), {'profissional': 'invalido'}).status_code, 200)

    def test_autor_e_admin_editam(self):
        for user in [self.autor, self.admin]:
            self.client.force_login(user)
            self.assertEqual(self.client.post(reverse('editar_prontuario', args=[self.registro.pk]), self.dados_registro()).status_code, 302)
        self.registro.refresh_from_db()
        self.assertEqual(self.registro.evolucao, 'Novo registro')

    def test_revogacao_bloqueia_autor(self):
        self.client.force_login(self.autor)
        self.paciente.profissionais.remove(self.autor)
        self.assertEqual(self.client.get(reverse('detalhe_prontuario', args=[self.registro.pk])).status_code, 404)

    def test_desativacao_bloqueia_sessao_aberta(self):
        self.client.force_login(self.autor)
        Usuario.objects.filter(pk=self.autor.pk).update(ativo=False)
        self.assertRedirects(self.client.get(reverse('detalhe_prontuario', args=[self.registro.pk])), reverse('login'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def dados_paciente(self):
        return dict(nome=self.paciente.nome, data_nascimento='2010-01-01', sexo='F', nome_responsavel='Responsavel', telefone_responsavel='43999999999', telefone='43999999999', parentesco_responsavel='Mãe', diagnostico='Alterado', profissionais=[self.fora.pk])

    def test_recepcao_nao_altera_clinico_nem_vinculos(self):
        self.client.force_login(self.recepcao)
        self.assertEqual(self.client.post(reverse('editar_paciente', args=[self.paciente.pk]), self.dados_paciente()).status_code, 302)
        self.paciente.refresh_from_db()
        self.assertEqual(self.paciente.diagnostico, 'DIAGNOSTICO_SIGILOSO')
        self.assertFalse(self.paciente.profissionais.filter(pk=self.fora.pk).exists())

    def test_admin_nao_altera_vinculos_diretamente_pelo_cadastro(self):
        self.client.force_login(self.admin)
        self.assertNotContains(self.client.get(reverse('editar_paciente', args=[self.paciente.pk])), 'id_profissionais')
        self.assertEqual(self.client.post(reverse('editar_paciente', args=[self.paciente.pk]), self.dados_paciente()).status_code, 302)
        self.assertFalse(self.paciente.profissionais.filter(pk=self.fora.pk).exists())

    def test_anonimo_precisa_login(self):
        self.assertEqual(self.client.get(reverse('detalhe_prontuario', args=[self.registro.pk])).status_code, 302)
        response = self.client.get(reverse('relatorios_prontuarios'), {'formato': 'pdf'})
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)

    def test_arquivar_preserva_historico_e_reativar_restaura_lista(self):
        self.client.force_login(self.admin)
        url = reverse('arquivar_paciente', args=[self.paciente.pk])
        self.assertContains(self.client.get(url), 'Arquivar paciente')
        self.paciente.refresh_from_db()
        self.assertTrue(self.paciente.ativo)
        self.assertEqual(self.client.post(url).status_code, 302)
        self.paciente.refresh_from_db()
        self.assertFalse(self.paciente.ativo)
        self.assertTrue(Prontuario.objects.filter(pk=self.registro.pk).exists())
        self.assertEqual(list(self.client.get(reverse('lista_pacientes')).context['page_obj']), [])
        self.assertContains(self.client.get(reverse('lista_pacientes'), {'status': 'arquivados'}), self.paciente.nome)
        self.assertContains(self.client.get(reverse('detalhe_paciente', args=[self.paciente.pk])), 'EVOLUCAO_SIGILOSA')
        self.assertEqual(self.client.post(reverse('criar_prontuario', args=[self.paciente.pk]), self.dados_registro()).status_code, 403)
        self.assertEqual(self.client.get(reverse('reativar_paciente', args=[self.paciente.pk])).status_code, 405)
        self.assertEqual(self.client.post(reverse('reativar_paciente', args=[self.paciente.pk])).status_code, 302)
        self.assertContains(self.client.get(reverse('lista_pacientes')), self.paciente.nome)

    def test_recepcao_e_profissional_nao_arquivam(self):
        for user in [self.recepcao, self.autor]:
            self.client.force_login(user)
            for nome in ['arquivar_paciente', 'excluir_paciente', 'reativar_paciente']:
                self.assertEqual(self.client.post(reverse(nome, args=[self.paciente.pk])).status_code, 403)
        self.paciente.refresh_from_db()
        self.assertTrue(self.paciente.ativo)

    def test_exclusao_direta_protegida_e_url_antiga_arquiva(self):
        from django.db.models.deletion import ProtectedError
        with self.assertRaises(ProtectedError):
            self.paciente.delete()
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(reverse('excluir_paciente', args=[self.paciente.pk])).status_code, 302)
        self.assertTrue(Paciente.objects.filter(pk=self.paciente.pk).exists())
        self.assertTrue(Prontuario.objects.filter(pk=self.registro.pk).exists())

    def test_fluxo_login_cadastro_busca_registro_e_consulta_equipe(self):
        self.admin.set_password('SenhaTeste2026!')
        self.admin.save()
        self.assertEqual(self.client.post(reverse('login'), {'username': self.admin.username, 'password': 'SenhaTeste2026!'}).status_code, 302)
        dados = self.dados_paciente()
        dados.update(nome='Paciente do fluxo', profissionais=[self.autor.pk, self.colega.pk], cep='01001000', rua='Praça da Sé', numero='123', bairro='Sé', cidade='São Paulo', estado='SP')
        self.assertEqual(self.client.post(reverse('criar_paciente'), dados).status_code, 302)
        paciente = Paciente.objects.get(nome='Paciente do fluxo')
        self.assertEqual(paciente.cep, '01001-000')
        self.assertContains(self.client.get(reverse('lista_pacientes'), {'q': 'Paciente do fluxo'}), paciente.nome)
        self.client.force_login(self.autor)
        self.assertEqual(self.client.post(reverse('adicionar_meu_paciente', args=[paciente.pk])).status_code, 302)
        solicitacao = SolicitacaoVinculo.objects.get(paciente=paciente, profissional=self.autor)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(reverse('decidir_solicitacao_vinculo', args=[solicitacao.pk, 'aprovar'])).status_code, 302)
        self.client.force_login(self.colega)
        self.assertEqual(self.client.post(reverse('adicionar_meu_paciente', args=[paciente.pk])).status_code, 302)
        solicitacao_colega = SolicitacaoVinculo.objects.get(paciente=paciente, profissional=self.colega)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(reverse('decidir_solicitacao_vinculo', args=[solicitacao_colega.pk, 'aprovar'])).status_code, 302)
        self.client.force_login(self.autor)
        self.assertEqual(self.client.post(reverse('criar_prontuario', args=[paciente.pk]), self.dados_registro()).status_code, 302)
        registro = paciente.prontuarios.get()
        self.client.force_login(self.colega)
        self.assertContains(self.client.get(reverse('detalhe_prontuario', args=[registro.pk])), 'Novo registro')


class DataConsultaLocalTests(TestCase):
    def test_form_usa_data_local(self):
        with patch('django.utils.timezone.localdate', return_value=date(2030, 1, 1)):
            form = ProntuarioForm()
            self.assertEqual(
                form.fields['data_consulta'].widget.attrs['max'], '2030-01-01',
            )
            self.assertEqual(form.initial['data_consulta'], '2030-01-01')

            valido = ProntuarioForm(data={
                'tipo_consulta': 'retorno',
                'data_consulta': '2030-01-01',
                'evolucao': 'Consulta no dia local',
            })
            self.assertTrue(valido.is_valid(), valido.errors)

            futuro = ProntuarioForm(data={
                'tipo_consulta': 'retorno',
                'data_consulta': '2030-01-02',
                'evolucao': 'Consulta futura',
            })
            self.assertFalse(futuro.is_valid())
            self.assertIn('data_consulta', futuro.errors)
