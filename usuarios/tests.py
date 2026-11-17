from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.contrib.admin.sites import AdminSite
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .admin import TentativaAcessoAdmin, UsuarioAdmin
from . import seguranca
from .forms import UsuarioCriacaoForm, UsuarioEdicaoForm
from .models import TentativaAcesso, Usuario
from auditoria.models import LogAuditoria
from auditoria.services import FalhaAuditoriaObrigatoria


class UsuarioTelefoneTests(TestCase):
    def dados(self, **extras):
        dados = dict(
            username='novo_usuario', first_name='Novo', last_name='Usuario',
            email='novo@example.com', perfil='profissional', especialidade='',
            registro_profissional='', telefone='43999999999',
            password1='SenhaForte2026!', password2='SenhaForte2026!',
        )
        dados.update(extras)
        return dados

    def test_telefone_obrigatorio(self):
        for valor in ['', '   ']:
            form = UsuarioCriacaoForm(data=self.dados(telefone=valor))
            self.assertFalse(form.is_valid())
            self.assertIn('telefone', form.errors)

    def test_telefone_formatado_e_normalizado(self):
        form = UsuarioCriacaoForm(data=self.dados(telefone='43 99999 9999'))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['telefone'], '(43) 99999-9999')

    def test_telefone_de_10_digitos_e_normalizado(self):
        form = UsuarioCriacaoForm(data=self.dados(telefone='43 3333 4444'))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['telefone'], '(43) 3333-4444')

    def test_telefone_invalido_rejeitado_na_criacao(self):
        for valor in ['123456789', '123456789012', 'abcdefghij', '43 9999-999']:
            with self.subTest(valor=valor):
                form = UsuarioCriacaoForm(data=self.dados(telefone=valor))
                self.assertFalse(form.is_valid())
                self.assertIn('telefone', form.errors)
                self.assertIn('10 ou 11 números', str(form.errors['telefone']))

    def test_telefone_invalido_rejeitado_na_edicao(self):
        alvo = Usuario.objects.create_user(
            username='telefone_edicao', password='SenhaForte2026!',
            perfil='recepcionista', telefone='(43) 99999-9999',
        )
        admin = Usuario.objects.create_user(
            username='admin_telefone_edicao', password='SenhaForte2026!',
            perfil='admin', telefone='(43) 99999-9999',
        )
        for valor in ['123456789', '123456789012', 'abcdefghij', '43 9999-999']:
            with self.subTest(valor=valor):
                form = UsuarioEdicaoForm(
                    data={
                        'username': alvo.username,
                        'first_name': 'Telefone',
                        'last_name': 'Edição',
                        'email': '',
                        'perfil': 'recepcionista',
                        'especialidade': '',
                        'registro_profissional': '',
                        'telefone': valor,
                        'ativo': 'on',
                    },
                    instance=alvo,
                    user=admin,
                )
                self.assertFalse(form.is_valid())
                self.assertIn('telefone', form.errors)
                self.assertIn('10 ou 11 números', str(form.errors['telefone']))


class SenhaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(
            username='admin_senha', password='SenhaAdmin2026!', perfil='admin',
            telefone='43999999999',
        )
        cls.usuario = Usuario.objects.create_user(
            username='usuario_senha', password='SenhaAtual2026!', perfil='recepcionista',
            telefone='43999999999',
        )

    def dados_novo_usuario(self):
        return dict(
            username='novo_senha', first_name='Novo', last_name='Usuario',
            email='novo@example.com', perfil='recepcionista', especialidade='',
            registro_profissional='', telefone='43999999999',
            password1='SenhaForte2026!', password2='SenhaForte2026!',
        )

    def dados_troca(self, nova='SenhaNova2026!'):
        return dict(
            old_password='SenhaAtual2026!',
            new_password1=nova,
            new_password2=nova,
        )

    def test_admin_cria_usuario_com_flag_ativa(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(reverse('criar_usuario'), self.dados_novo_usuario())
        self.assertRedirects(resposta, reverse('lista_usuarios'))
        usuario = Usuario.objects.get(username='novo_senha')
        self.assertTrue(usuario.deve_trocar_senha)
        self.assertIsNone(usuario.senha_alterada_em)

    def test_usuario_existente_nao_e_forcado(self):
        self.client.force_login(self.usuario)
        self.assertFalse(self.usuario.deve_trocar_senha)
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)

    def test_senha_provisoria_redireciona(self):
        Usuario.objects.filter(pk=self.usuario.pk).update(deve_trocar_senha=True)
        self.client.force_login(self.usuario)
        self.assertRedirects(self.client.get(reverse('dashboard')), reverse('alterar_senha'))
        self.assertRedirects(self.client.get(reverse('lista_usuarios')), reverse('alterar_senha'))
        self.client.logout()
        resposta = self.client.post(reverse('login'), {
            'username': 'usuario_senha', 'password': 'SenhaAtual2026!',
        })
        self.assertRedirects(resposta, reverse('alterar_senha'))

    def test_logout_funciona_com_flag_ativa(self):
        Usuario.objects.filter(pk=self.usuario.pk).update(deve_trocar_senha=True)
        self.client.force_login(self.usuario)
        resposta = self.client.post(reverse('logout'))
        self.assertRedirects(resposta, reverse('login'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_troca_senha_limpa_flag_e_mantem_sessao(self):
        Usuario.objects.filter(pk=self.usuario.pk).update(deve_trocar_senha=True)
        self.client.force_login(self.usuario)
        resposta = self.client.post(reverse('alterar_senha'), self.dados_troca())
        self.assertRedirects(resposta, reverse('dashboard'))
        self.usuario.refresh_from_db()
        self.assertFalse(self.usuario.deve_trocar_senha)
        self.assertIsNotNone(self.usuario.senha_alterada_em)
        self.assertTrue(self.usuario.check_password('SenhaNova2026!'))
        self.assertIn('_auth_user_id', self.client.session)
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)

    def test_perfil_permite_alterar_senha_a_qualquer_momento(self):
        self.client.force_login(self.usuario)
        self.assertContains(self.client.get(reverse('perfil')), reverse('alterar_senha'))
        resposta = self.client.post(reverse('alterar_senha'), self.dados_troca())
        self.assertRedirects(resposta, reverse('dashboard'))
        self.usuario.refresh_from_db()
        self.assertFalse(self.usuario.deve_trocar_senha)
        self.assertIsNotNone(self.usuario.senha_alterada_em)
        self.assertTrue(self.usuario.check_password('SenhaNova2026!'))

    def test_senha_fraca_e_rejeitada(self):
        self.client.force_login(self.usuario)
        resposta = self.client.post(reverse('alterar_senha'), self.dados_troca('123'))
        self.assertEqual(resposta.status_code, 200)
        self.assertIn('new_password2', resposta.context['form'].errors)
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password('SenhaAtual2026!'))
        self.assertIsNone(self.usuario.senha_alterada_em)

    def test_admin_reseta_senha_sem_exibir_a_temporaria(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(reverse('redefinir_senha', args=[self.usuario.pk]), {
            'nova_senha': 'TempSenha2026!', 'confirmacao': 'TempSenha2026!',
        })
        self.assertRedirects(resposta, reverse('lista_usuarios'))
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.deve_trocar_senha)
        self.assertTrue(self.usuario.check_password('TempSenha2026!'))
        self.assertNotContains(self.client.get(reverse('lista_usuarios')), 'TempSenha2026!')
        self.client.logout()
        resposta = self.client.post(reverse('login'), {
            'username': 'usuario_senha', 'password': 'TempSenha2026!',
        })
        self.assertRedirects(resposta, reverse('alterar_senha'))

    def test_admin_reset_exige_perfil_administrativo(self):
        self.client.force_login(self.usuario)
        resposta = self.client.post(reverse('redefinir_senha', args=[self.admin.pk]), {
            'nova_senha': 'TempSenha2026!', 'confirmacao': 'TempSenha2026!',
        })
        self.assertEqual(resposta.status_code, 403)

    def test_admin_reset_rejeita_senha_fraca(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(reverse('redefinir_senha', args=[self.usuario.pk]), {
            'nova_senha': '123', 'confirmacao': '123',
        })
        self.assertEqual(resposta.status_code, 200)
        self.assertIn('nova_senha', resposta.context['form'].errors)
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password('SenhaAtual2026!'))
        self.assertFalse(self.usuario.deve_trocar_senha)

    def test_admin_exibe_flag_no_django_admin(self):
        self.assertIn('deve_trocar_senha', UsuarioAdmin.list_display)
        campos = [campo for _, opcoes in UsuarioAdmin.fieldsets for campo in opcoes['fields']]
        self.assertIn('deve_trocar_senha', campos)


class RedefinirSenhaPermissoesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(
            username='admin_comum', password='SenhaAdmin2026!', perfil='admin',
            telefone='43999999999',
        )
        cls.master = Usuario.objects.create_user(
            username='master_conta', password='SenhaMaster2026!', perfil='master',
            telefone='43999999999',
        )
        cls.outro_master = Usuario.objects.create_user(
            username='outro_master', password='SenhaOutro2026!', perfil='master',
            telefone='43999999999',
        )
        cls.superusuario = Usuario.objects.create_superuser(
            username='super_conta', password='SenhaSuper2026!', perfil='admin',
            telefone='43999999999',
        )
        cls.comum = Usuario.objects.create_user(
            username='comum_conta', password='SenhaComum2026!', perfil='recepcionista',
            telefone='43999999999',
        )

    def dados_reset(self, senha='TempSenha2026!'):
        return {'nova_senha': senha, 'confirmacao': senha}

    def test_admin_nao_reseta_senha_de_master(self):
        self.client.force_login(self.admin)
        self.assertEqual(
            self.client.get(reverse('redefinir_senha', args=[self.master.pk])).status_code,
            403,
        )
        resposta = self.client.post(
            reverse('redefinir_senha', args=[self.master.pk]), self.dados_reset(),
        )
        self.assertEqual(resposta.status_code, 403)
        self.master.refresh_from_db()
        self.assertTrue(self.master.check_password('SenhaMaster2026!'))
        self.assertFalse(self.master.deve_trocar_senha)
        self.assertFalse(
            LogAuditoria.objects.filter(acao=LogAuditoria.ACAO_USUARIO_SENHA_REDEFINIDA).exists()
        )

    def test_admin_nao_reseta_senha_de_superusuario(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(
            reverse('redefinir_senha', args=[self.superusuario.pk]), self.dados_reset(),
        )
        self.assertEqual(resposta.status_code, 403)
        self.superusuario.refresh_from_db()
        self.assertTrue(self.superusuario.check_password('SenhaSuper2026!'))
        self.assertFalse(self.superusuario.deve_trocar_senha)
        self.assertFalse(
            LogAuditoria.objects.filter(acao=LogAuditoria.ACAO_USUARIO_SENHA_REDEFINIDA).exists()
        )

    def test_master_reseta_senha_de_master_e_audita(self):
        self.client.force_login(self.master)
        resposta = self.client.post(
            reverse('redefinir_senha', args=[self.outro_master.pk]), self.dados_reset(),
        )
        self.assertRedirects(resposta, reverse('lista_usuarios'))
        self.outro_master.refresh_from_db()
        self.assertTrue(self.outro_master.check_password('TempSenha2026!'))
        self.assertTrue(self.outro_master.deve_trocar_senha)
        log = LogAuditoria.objects.get(acao=LogAuditoria.ACAO_USUARIO_SENHA_REDEFINIDA)
        self.assertEqual(log.usuario, self.master)
        self.assertEqual(log.detalhes['alvo_id'], self.outro_master.pk)
        self.assertEqual(log.detalhes['alvo_username'], 'outro_master')
        self.assertEqual(log.detalhes['alvo_perfil'], 'master')
        self.assertFalse(log.detalhes['alvo_superuser'])
        self.assertNotIn('TempSenha2026!', str(log.detalhes))

    def test_master_reseta_senha_de_superusuario(self):
        self.client.force_login(self.master)
        resposta = self.client.post(
            reverse('redefinir_senha', args=[self.superusuario.pk]), self.dados_reset(),
        )
        self.assertRedirects(resposta, reverse('lista_usuarios'))
        self.superusuario.refresh_from_db()
        self.assertTrue(self.superusuario.check_password('TempSenha2026!'))
        log = LogAuditoria.objects.get(acao=LogAuditoria.ACAO_USUARIO_SENHA_REDEFINIDA)
        self.assertEqual(log.usuario, self.master)
        self.assertTrue(log.detalhes['alvo_superuser'])

    def test_admin_continua_resetando_conta_comum_e_audita(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(
            reverse('redefinir_senha', args=[self.comum.pk]), self.dados_reset(),
        )
        self.assertRedirects(resposta, reverse('lista_usuarios'))
        self.comum.refresh_from_db()
        self.assertTrue(self.comum.check_password('TempSenha2026!'))
        self.assertTrue(self.comum.deve_trocar_senha)
        log = LogAuditoria.objects.get(acao=LogAuditoria.ACAO_USUARIO_SENHA_REDEFINIDA)
        self.assertEqual(log.usuario, self.admin)
        self.assertEqual(log.detalhes['alvo_username'], 'comum_conta')
        self.assertNotIn('TempSenha2026!', str(log.detalhes))

    def test_lista_oculta_reset_de_master_para_admin(self):
        self.client.force_login(self.admin)
        resposta = self.client.get(reverse('lista_usuarios'))
        self.assertNotContains(resposta, reverse('redefinir_senha', args=[self.master.pk]))
        self.assertNotContains(resposta, reverse('redefinir_senha', args=[self.superusuario.pk]))
        self.assertContains(resposta, reverse('redefinir_senha', args=[self.comum.pk]))

    def test_falha_na_auditoria_reverte_reset_de_senha(self):
        self.client.force_login(self.admin)
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.client.post(
                        reverse('redefinir_senha', args=[self.comum.pk]),
                        self.dados_reset(),
                    )
        self.comum.refresh_from_db()
        self.assertTrue(self.comum.check_password('SenhaComum2026!'))
        self.assertFalse(self.comum.deve_trocar_senha)
        self.assertFalse(LogAuditoria.objects.exists())

    def test_lista_exibe_reset_de_master_para_master(self):
        self.client.force_login(self.master)
        resposta = self.client.get(reverse('lista_usuarios'))
        self.assertContains(resposta, reverse('redefinir_senha', args=[self.outro_master.pk]))
        self.assertContains(resposta, reverse('redefinir_senha', args=[self.superusuario.pk]))


class GestaoUsuariosPermissoesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(
            username='admin_gestao', password='SenhaAdmin2026!', perfil='admin',
            first_name='Admin', last_name='Comum', telefone='43999999999',
        )
        cls.master = Usuario.objects.create_user(
            username='master_gestao', password='SenhaMaster2026!', perfil='master',
            first_name='Master', last_name='Principal', telefone='43999999999',
        )
        cls.superusuario = Usuario.objects.create_superuser(
            username='super_gestao', password='SenhaSuper2026!', perfil='admin',
            first_name='Super', last_name='Usuario', telefone='43999999999',
        )
        cls.comum = Usuario.objects.create_user(
            username='comum_gestao', password='SenhaComum2026!', perfil='recepcionista',
            first_name='Comum', last_name='Usuario', telefone='43999999999',
        )
        cls.outro_comum = Usuario.objects.create_user(
            username='outro_comum_gestao', password='SenhaOutro2026!', perfil='profissional',
            first_name='Outro', last_name='Comum', telefone='43999999999',
        )

    def dados_criacao(self, **extras):
        dados = {
            'username': 'novo_gestao',
            'first_name': 'Novo',
            'last_name': 'Usuario',
            'email': 'novo@example.com',
            'perfil': 'recepcionista',
            'especialidade': '',
            'registro_profissional': '',
            'telefone': '43999999999',
            'password1': 'SenhaForte2026!',
            'password2': 'SenhaForte2026!',
        }
        dados.update(extras)
        return dados

    def dados_edicao(self, usuario, **extras):
        dados = {
            'username': usuario.username,
            'first_name': usuario.first_name or 'Nome',
            'last_name': usuario.last_name or 'Sobrenome',
            'email': usuario.email or '',
            'perfil': usuario.perfil,
            'especialidade': usuario.especialidade or '',
            'registro_profissional': usuario.registro_profissional or '',
            'telefone': usuario.telefone or '43999999999',
            'ativo': 'on' if usuario.ativo else '',
        }
        dados.update(extras)
        return dados

    def test_admin_nao_cria_usuario_master(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(
            reverse('criar_usuario'),
            self.dados_criacao(perfil='master', username='master_criado_admin'),
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertIn('perfil', resposta.context['form'].errors)
        self.assertFalse(Usuario.objects.filter(username='master_criado_admin').exists())

    def test_admin_nao_promove_usuario_comum_a_master(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(
            reverse('editar_usuario', args=[self.comum.pk]),
            self.dados_edicao(self.comum, perfil='master'),
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertIn('perfil', resposta.context['form'].errors)
        self.comum.refresh_from_db()
        self.assertEqual(self.comum.perfil, 'recepcionista')

    def test_admin_nao_promove_a_si_mesmo_a_master(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(
            reverse('editar_usuario', args=[self.admin.pk]),
            self.dados_edicao(self.admin, perfil='master'),
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertIn('perfil', resposta.context['form'].errors)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.perfil, 'admin')

    def test_admin_nao_edita_master_existente(self):
        self.client.force_login(self.admin)
        url = reverse('editar_usuario', args=[self.master.pk])
        self.assertEqual(self.client.get(url).status_code, 403)
        resposta = self.client.post(
            url,
            self.dados_edicao(self.master, first_name='Alterado', perfil='recepcionista'),
        )
        self.assertEqual(resposta.status_code, 403)
        self.master.refresh_from_db()
        self.assertEqual(self.master.first_name, 'Master')
        self.assertEqual(self.master.perfil, 'master')

    def test_admin_nao_edita_superusuario(self):
        self.client.force_login(self.admin)
        url = reverse('editar_usuario', args=[self.superusuario.pk])
        self.assertEqual(self.client.get(url).status_code, 403)
        resposta = self.client.post(
            url,
            self.dados_edicao(self.superusuario, first_name='Alterado'),
        )
        self.assertEqual(resposta.status_code, 403)
        self.superusuario.refresh_from_db()
        self.assertEqual(self.superusuario.first_name, 'Super')
        self.assertTrue(self.superusuario.is_superuser)

    def test_formulario_edicao_bloqueia_admin_em_master(self):
        form = UsuarioEdicaoForm(
            data=self.dados_edicao(self.master),
            instance=self.master,
            user=self.admin,
        )
        self.assertFalse(form.is_valid())
        self.assertIn('Apenas usuários master', str(form.errors))

    def test_master_cria_usuario_master(self):
        self.client.force_login(self.master)
        resposta = self.client.post(
            reverse('criar_usuario'),
            self.dados_criacao(perfil='master', username='master_criado_master'),
        )
        self.assertRedirects(resposta, reverse('lista_usuarios'))
        usuario = Usuario.objects.get(username='master_criado_master')
        self.assertEqual(usuario.perfil, 'master')
        self.assertTrue(usuario.deve_trocar_senha)

    def test_master_promove_usuario_comum_a_master(self):
        self.client.force_login(self.master)
        resposta = self.client.post(
            reverse('editar_usuario', args=[self.comum.pk]),
            self.dados_edicao(self.comum, perfil='master'),
        )
        self.assertRedirects(resposta, reverse('lista_usuarios'))
        self.comum.refresh_from_db()
        self.assertEqual(self.comum.perfil, 'master')

    def test_master_edita_master_e_superusuario(self):
        self.client.force_login(self.master)
        resposta = self.client.post(
            reverse('editar_usuario', args=[self.master.pk]),
            self.dados_edicao(self.master, first_name='Master Editado'),
        )
        self.assertRedirects(resposta, reverse('lista_usuarios'))
        self.master.refresh_from_db()
        self.assertEqual(self.master.first_name, 'Master Editado')

        resposta = self.client.post(
            reverse('editar_usuario', args=[self.superusuario.pk]),
            self.dados_edicao(self.superusuario, first_name='Super Editado'),
        )
        self.assertRedirects(resposta, reverse('lista_usuarios'))
        self.superusuario.refresh_from_db()
        self.assertEqual(self.superusuario.first_name, 'Super Editado')

    def test_admin_cria_e_edita_usuario_comum(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(
            reverse('criar_usuario'),
            self.dados_criacao(username='comum_criado_admin'),
        )
        self.assertRedirects(resposta, reverse('lista_usuarios'))
        criado = Usuario.objects.get(username='comum_criado_admin')
        self.assertEqual(criado.perfil, 'recepcionista')

        resposta = self.client.post(
            reverse('editar_usuario', args=[self.comum.pk]),
            self.dados_edicao(self.comum, first_name='Comum Editado'),
        )
        self.assertRedirects(resposta, reverse('lista_usuarios'))
        self.comum.refresh_from_db()
        self.assertEqual(self.comum.first_name, 'Comum Editado')

    def test_admin_pode_alterar_perfil_entre_nao_master(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(
            reverse('editar_usuario', args=[self.comum.pk]),
            self.dados_edicao(self.comum, perfil='profissional'),
        )
        self.assertRedirects(resposta, reverse('lista_usuarios'))
        self.comum.refresh_from_db()
        self.assertEqual(self.comum.perfil, 'profissional')

    def test_admin_nao_injeta_is_superuser_na_criacao(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(
            reverse('criar_usuario'),
            self.dados_criacao(
                username='comum_injetado', is_superuser='on', is_staff='on',
            ),
        )
        self.assertRedirects(resposta, reverse('lista_usuarios'))
        criado = Usuario.objects.get(username='comum_injetado')
        self.assertFalse(criado.is_superuser)
        self.assertFalse(criado.is_staff)
        self.assertEqual(criado.perfil, 'recepcionista')

    def test_admin_nao_injeta_is_superuser_na_edicao(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(
            reverse('editar_usuario', args=[self.comum.pk]),
            self.dados_edicao(self.comum, is_superuser='on', is_staff='on'),
        )
        self.assertRedirects(resposta, reverse('lista_usuarios'))
        self.comum.refresh_from_db()
        self.assertFalse(self.comum.is_superuser)
        self.assertFalse(self.comum.is_staff)
        self.assertEqual(self.comum.perfil, 'recepcionista')

    def test_lista_oculta_edicao_de_master_para_admin(self):
        self.client.force_login(self.admin)
        resposta = self.client.get(reverse('lista_usuarios'))
        self.assertNotContains(resposta, reverse('editar_usuario', args=[self.master.pk]))
        self.assertNotContains(resposta, reverse('editar_usuario', args=[self.superusuario.pk]))
        self.assertContains(resposta, reverse('editar_usuario', args=[self.comum.pk]))

    def test_lista_exibe_edicao_de_master_para_master(self):
        self.client.force_login(self.master)
        resposta = self.client.get(reverse('lista_usuarios'))
        self.assertContains(resposta, reverse('editar_usuario', args=[self.master.pk]))
        self.assertContains(resposta, reverse('editar_usuario', args=[self.superusuario.pk]))

    def test_formulario_criacao_oculta_master_para_admin(self):
        self.client.force_login(self.admin)
        resposta = self.client.get(reverse('criar_usuario'))
        choices = dict(resposta.context['form'].fields['perfil'].choices)
        self.assertNotIn('master', choices)

    def test_formulario_edicao_oculta_master_para_admin(self):
        self.client.force_login(self.admin)
        resposta = self.client.get(reverse('editar_usuario', args=[self.comum.pk]))
        choices = dict(resposta.context['form'].fields['perfil'].choices)
        self.assertNotIn('master', choices)

    def test_formulario_edicao_exibe_master_para_master(self):
        self.client.force_login(self.master)
        resposta = self.client.get(reverse('editar_usuario', args=[self.comum.pk]))
        choices = dict(resposta.context['form'].fields['perfil'].choices)
        self.assertIn('master', choices)


class AuditoriaGestaoUsuariosTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(
            username='admin_auditoria_usuarios', password='SenhaAdmin2026!', perfil='admin',
            first_name='Admin', last_name='Auditoria', email='admin.aud@example.com',
            telefone='(43) 99999-9999',
        )
        cls.master = Usuario.objects.create_user(
            username='master_auditoria_usuarios', password='SenhaMaster2026!', perfil='master',
            first_name='Master', last_name='Auditoria', email='master.aud@example.com',
            telefone='(43) 99999-9999',
        )
        cls.comum = Usuario.objects.create_user(
            username='comum_auditoria_usuarios', password='SenhaComum2026!', perfil='recepcionista',
            first_name='Comum', last_name='Auditoria', email='comum.aud@example.com',
            telefone='(43) 99999-9999',
        )
        cls.inativo = Usuario.objects.create_user(
            username='inativo_auditoria_usuarios', password='SenhaInativo2026!', perfil='profissional',
            first_name='Inativo', last_name='Auditoria', email='inativo.aud@example.com',
            telefone='(43) 99999-9999', ativo=False,
        )
        cls.superusuario = Usuario.objects.create_superuser(
            username='super_auditoria_usuarios', password='SenhaSuper2026!', perfil='admin',
            first_name='Super', last_name='Auditoria', email='super.aud@example.com',
            telefone='(43) 99999-9999',
        )

    def dados_criacao(self, **extras):
        dados = {
            'username': 'novo_auditoria',
            'first_name': 'Novo',
            'last_name': 'Auditoria',
            'email': 'novo.aud@example.com',
            'perfil': 'recepcionista',
            'especialidade': '',
            'registro_profissional': '',
            'telefone': '(43) 99999-9999',
            'password1': 'SenhaNova2026!',
            'password2': 'SenhaNova2026!',
        }
        dados.update(extras)
        return dados

    def dados_edicao(self, usuario, **extras):
        dados = {
            'username': usuario.username,
            'first_name': usuario.first_name,
            'last_name': usuario.last_name,
            'email': usuario.email,
            'perfil': usuario.perfil,
            'especialidade': usuario.especialidade or '',
            'registro_profissional': usuario.registro_profissional or '',
            'telefone': usuario.telefone or '(43) 99999-9999',
            'ativo': 'on' if usuario.ativo else '',
        }
        dados.update(extras)
        return dados

    def test_criacao_registra_autor_alvo_acao_e_data(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(reverse('criar_usuario'), self.dados_criacao())
        self.assertRedirects(resposta, reverse('lista_usuarios'))
        criado = Usuario.objects.get(username='novo_auditoria')

        self.assertEqual(LogAuditoria.objects.count(), 1)
        log = LogAuditoria.objects.get()
        self.assertEqual(log.acao, LogAuditoria.ACAO_USUARIO_CRIADO)
        self.assertEqual(log.usuario, self.admin)
        self.assertIsNotNone(log.criado_em)
        self.assertEqual(log.detalhes['alvo_id'], criado.pk)
        self.assertEqual(log.detalhes['alvo_username'], 'novo_auditoria')
        self.assertEqual(log.detalhes['alvo_perfil'], 'recepcionista')
        self.assertFalse(log.detalhes['alvo_superuser'])
        self.assertTrue(log.detalhes['alvo_ativo'])

    def test_edicao_registra_campos_com_valores_anterior_e_novo(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(
            reverse('editar_usuario', args=[self.comum.pk]),
            self.dados_edicao(
                self.comum, first_name='Comum Editado', email='editado.aud@example.com',
                perfil='profissional',
            ),
        )
        self.assertRedirects(resposta, reverse('lista_usuarios'))
        self.comum.refresh_from_db()

        self.assertEqual(LogAuditoria.objects.count(), 1)
        log = LogAuditoria.objects.get()
        self.assertEqual(log.acao, LogAuditoria.ACAO_USUARIO_EDITADO)
        self.assertEqual(log.usuario, self.admin)
        self.assertEqual(log.detalhes['alvo_id'], self.comum.pk)
        self.assertEqual(log.detalhes['alvo_username'], 'comum_auditoria_usuarios')
        campos = log.detalhes['campos_alterados']
        self.assertEqual(set(campos), {'first_name', 'email', 'perfil'})
        self.assertEqual(campos['first_name'], {'anterior': 'Comum', 'novo': 'Comum Editado'})
        self.assertEqual(
            campos['email'],
            {'anterior': 'comum.aud@example.com', 'novo': 'editado.aud@example.com'},
        )
        self.assertEqual(campos['perfil'], {'anterior': 'recepcionista', 'novo': 'profissional'})

    def test_edicao_sem_mudancas_registra_um_unico_evento(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(
            reverse('editar_usuario', args=[self.comum.pk]),
            self.dados_edicao(self.comum),
        )
        self.assertRedirects(resposta, reverse('lista_usuarios'))
        self.assertEqual(LogAuditoria.objects.count(), 1)
        log = LogAuditoria.objects.get()
        self.assertEqual(log.acao, LogAuditoria.ACAO_USUARIO_EDITADO)
        self.assertEqual(log.detalhes['campos_alterados'], {})

    def test_desativacao_registra_evento_proprio_e_situacao(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(
            reverse('editar_usuario', args=[self.comum.pk]),
            self.dados_edicao(self.comum, ativo=''),
        )
        self.assertRedirects(resposta, reverse('lista_usuarios'))
        self.comum.refresh_from_db()
        self.assertFalse(self.comum.ativo)

        self.assertEqual(LogAuditoria.objects.count(), 1)
        log = LogAuditoria.objects.get()
        self.assertEqual(log.acao, LogAuditoria.ACAO_USUARIO_DESATIVADO)
        self.assertEqual(log.usuario, self.admin)
        self.assertEqual(
            log.detalhes['campos_alterados']['ativo'],
            {'anterior': True, 'novo': False},
        )
        self.assertEqual(log.detalhes['situacao'], {'anterior': 'ativo', 'novo': 'inativo'})
        self.assertFalse(
            LogAuditoria.objects.filter(acao=LogAuditoria.ACAO_USUARIO_EDITADO).exists()
        )

    def test_reativacao_registra_evento_proprio_e_situacao(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(
            reverse('editar_usuario', args=[self.inativo.pk]),
            self.dados_edicao(self.inativo, ativo='on'),
        )
        self.assertRedirects(resposta, reverse('lista_usuarios'))
        self.inativo.refresh_from_db()
        self.assertTrue(self.inativo.ativo)

        self.assertEqual(LogAuditoria.objects.count(), 1)
        log = LogAuditoria.objects.get()
        self.assertEqual(log.acao, LogAuditoria.ACAO_USUARIO_REATIVADO)
        self.assertEqual(log.usuario, self.admin)
        self.assertEqual(
            log.detalhes['campos_alterados']['ativo'],
            {'anterior': False, 'novo': True},
        )
        self.assertEqual(log.detalhes['situacao'], {'anterior': 'inativo', 'novo': 'ativo'})
        self.assertFalse(
            LogAuditoria.objects.filter(acao=LogAuditoria.ACAO_USUARIO_EDITADO).exists()
        )

    def test_eventos_nao_armazenam_senhas_hashes_ou_tokens(self):
        self.client.force_login(self.admin)
        self.client.post(reverse('criar_usuario'), self.dados_criacao())
        criado = Usuario.objects.get(username='novo_auditoria')
        hash_criacao = criado.password
        self.client.post(
            reverse('editar_usuario', args=[criado.pk]),
            self.dados_edicao(criado, first_name='Nome Alterado'),
        )
        self.client.post(
            reverse('redefinir_senha', args=[criado.pk]),
            {'nova_senha': 'TempSenha2026!', 'confirmacao': 'TempSenha2026!'},
        )
        criado.refresh_from_db()

        self.assertEqual(LogAuditoria.objects.count(), 3)
        for log in LogAuditoria.objects.all():
            detalhes = str(log.detalhes)
            self.assertNotIn('SenhaNova2026!', detalhes)
            self.assertNotIn('TempSenha2026!', detalhes)
            self.assertNotIn(hash_criacao, detalhes)
            self.assertNotIn(criado.password, detalhes)
            self.assertNotIn('password', detalhes.lower())
            self.assertNotIn('senha', detalhes.lower())
            self.assertNotIn('token', detalhes.lower())

    def test_falha_na_auditoria_reverte_criacao_de_usuario(self):
        self.client.force_login(self.admin)
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.client.post(reverse('criar_usuario'), self.dados_criacao())
        self.assertFalse(Usuario.objects.filter(username='novo_auditoria').exists())
        self.assertFalse(LogAuditoria.objects.exists())

    def test_integrity_error_ao_criar_usuario_vira_erro_de_username(self):
        self.client.force_login(self.admin)
        with (
            patch.object(
                UsuarioCriacaoForm, 'save',
                side_effect=IntegrityError('nome de usuário duplicado'),
            ),
            self.assertLogs('usuarios.views', level='WARNING') as logs,
        ):
            resposta = self.client.post(
                reverse('criar_usuario'), self.dados_criacao(),
            )

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'já está cadastrado')
        self.assertFalse(Usuario.objects.filter(username='novo_auditoria').exists())
        self.assertFalse(LogAuditoria.objects.exists())
        registros = '\n'.join(logs.output)
        self.assertIn('Nome de usuário duplicado', registros)
        self.assertEqual(logs.records[0].username, 'novo_auditoria')

    def test_excecao_inesperada_ao_criar_usuario_propaga_e_loga_sem_senha(self):
        self.client.force_login(self.admin)
        with (
            patch.object(
                UsuarioCriacaoForm, 'save',
                side_effect=ValueError('falha inesperada'),
            ),
            self.assertLogs('usuarios.views', level='ERROR') as logs,
            self.assertRaises(ValueError),
        ):
            self.client.post(
                reverse('criar_usuario'), self.dados_criacao(),
            )

        self.assertFalse(Usuario.objects.filter(username='novo_auditoria').exists())
        self.assertFalse(LogAuditoria.objects.exists())
        registros = '\n'.join(logs.output)
        self.assertIn('Falha inesperada ao criar usuário', registros)
        self.assertEqual(logs.records[0].username, 'novo_auditoria')
        self.assertNotIn('SenhaNova2026!', registros)

    def test_falha_na_auditoria_reverte_edicao_de_usuario(self):
        self.client.force_login(self.admin)
        with patch.object(LogAuditoria.objects, 'create', side_effect=RuntimeError('falha')):
            with self.assertLogs('auditoria.services', level='ERROR'):
                with self.assertRaises(FalhaAuditoriaObrigatoria):
                    self.client.post(
                        reverse('editar_usuario', args=[self.comum.pk]),
                        self.dados_edicao(self.comum, first_name='Nao Persistir'),
                    )
        self.comum.refresh_from_db()
        self.assertEqual(self.comum.first_name, 'Comum')
        self.assertFalse(LogAuditoria.objects.exists())

    def test_criacao_de_master_negada_nao_gera_auditoria(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(
            reverse('criar_usuario'),
            self.dados_criacao(perfil='master', username='master_tentativa'),
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertIn('perfil', resposta.context['form'].errors)
        self.assertFalse(Usuario.objects.filter(username='master_tentativa').exists())
        self.assertFalse(LogAuditoria.objects.exists())

    def test_edicao_negada_de_master_e_superusuario_nao_gera_auditoria(self):
        self.client.force_login(self.admin)
        for alvo in (self.master, self.superusuario):
            with self.subTest(alvo=alvo.username):
                url = reverse('editar_usuario', args=[alvo.pk])
                self.assertEqual(self.client.get(url).status_code, 403)
                resposta = self.client.post(
                    url, self.dados_edicao(alvo, first_name='Tentativa'),
                )
                self.assertEqual(resposta.status_code, 403)
        self.assertFalse(LogAuditoria.objects.exists())

    def test_usuario_sem_permissao_nao_gera_auditoria(self):
        self.client.force_login(self.comum)
        resposta = self.client.post(reverse('criar_usuario'), self.dados_criacao())
        self.assertRedirects(resposta, reverse('dashboard'))
        resposta = self.client.post(
            reverse('editar_usuario', args=[self.inativo.pk]),
            self.dados_edicao(self.inativo, first_name='Tentativa'),
        )
        self.assertRedirects(resposta, reverse('dashboard'))
        self.assertFalse(LogAuditoria.objects.exists())

    def test_master_cria_master_e_auditoria_registra_autor_e_alvo(self):
        self.client.force_login(self.master)
        resposta = self.client.post(
            reverse('criar_usuario'),
            self.dados_criacao(username='master_criado_auditoria', perfil='master'),
        )
        self.assertRedirects(resposta, reverse('lista_usuarios'))
        criado = Usuario.objects.get(username='master_criado_auditoria')
        log = LogAuditoria.objects.get()
        self.assertEqual(log.acao, LogAuditoria.ACAO_USUARIO_CRIADO)
        self.assertEqual(log.usuario, self.master)
        self.assertEqual(log.detalhes['alvo_id'], criado.pk)
        self.assertEqual(log.detalhes['alvo_perfil'], 'master')

    def test_reset_de_senha_continua_gerando_exatamente_um_evento_u01(self):
        self.client.force_login(self.admin)
        self.client.post(reverse('criar_usuario'), self.dados_criacao())
        criado = Usuario.objects.get(username='novo_auditoria')
        self.client.post(
            reverse('editar_usuario', args=[criado.pk]),
            self.dados_edicao(criado, first_name='Nome Alterado'),
        )
        self.client.post(
            reverse('redefinir_senha', args=[criado.pk]),
            {'nova_senha': 'TempSenha2026!', 'confirmacao': 'TempSenha2026!'},
        )

        logs_reset = LogAuditoria.objects.filter(
            acao=LogAuditoria.ACAO_USUARIO_SENHA_REDEFINIDA,
        )
        self.assertEqual(logs_reset.count(), 1)
        log = logs_reset.get()
        self.assertEqual(log.usuario, self.admin)
        self.assertEqual(log.detalhes['alvo_id'], criado.pk)
        self.assertEqual(log.detalhes['alvo_username'], 'novo_auditoria')
        self.assertNotIn('TempSenha2026!', str(log.detalhes))
        self.assertEqual(
            LogAuditoria.objects.filter(
                acao=LogAuditoria.ACAO_USUARIO_CRIADO,
            ).count(),
            1,
        )
        self.assertEqual(
            LogAuditoria.objects.filter(
                acao=LogAuditoria.ACAO_USUARIO_EDITADO,
            ).count(),
            1,
        )


class ForcaBrutaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = Usuario.objects.create_user(
            username='alvo_login', password='SenhaCorreta2026!', perfil='recepcionista',
            telefone='43999999999',
        )
        cls.outro = Usuario.objects.create_user(
            username='outro_login', password='SenhaCorreta2026!', perfil='recepcionista',
            telefone='43999999999',
        )
        cls.inativo = Usuario.objects.create_user(
            username='inativo_login', password='SenhaCorreta2026!', perfil='recepcionista',
            telefone='43999999999', ativo=False,
        )
        cls.superadmin = Usuario.objects.create_superuser(
            username='superadmin_login', password='SenhaAdmin2026!', perfil='admin',
            telefone='43999999999',
        )

    def tentar(self, username, password, ip='10.0.0.10', extra=None):
        meta = {'REMOTE_ADDR': ip}
        if extra:
            meta.update(extra)
        return self.client.post(reverse('login'), {'username': username, 'password': password}, **meta)

    def mensagens(self, response):
        return [str(mensagem) for mensagem in response.context['messages']]

    def test_cinco_falhas_bloqueia_mesmo_com_senha_correta(self):
        for _ in range(5):
            self.tentar('alvo_login', 'errada')
        tentativa = TentativaAcesso.objects.get(escopo='usuario', identificador='alvo_login')
        self.assertEqual(tentativa.falhas, 5)
        self.assertIsNotNone(tentativa.bloqueado_ate)
        resposta = self.tentar('alvo_login', 'SenhaCorreta2026!')
        self.assertEqual(resposta.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertContains(resposta, 'Muitas tentativas')

    def test_bloqueio_expira_com_relogio_simulado(self):
        agora = timezone.now()
        for _ in range(5):
            seguranca.registrar_falha('usuario', 'alvo_login', agora=agora)
        self.assertIsNotNone(
            seguranca.bloqueio_ativo('usuario', 'alvo_login', agora=agora + timedelta(minutes=14))
        )
        self.assertIsNone(
            seguranca.bloqueio_ativo('usuario', 'alvo_login', agora=agora + timedelta(minutes=16))
        )

    def test_sucesso_zera_usuario_e_alivia_contador_de_ip(self):
        for _ in range(4):
            self.tentar('alvo_login', 'errada')
        resposta = self.tentar('alvo_login', 'SenhaCorreta2026!')
        self.assertRedirects(resposta, reverse('dashboard'))
        tentativa = TentativaAcesso.objects.get(escopo='usuario', identificador='alvo_login')
        self.assertEqual(tentativa.falhas, 0)
        self.assertIsNone(tentativa.bloqueado_ate)
        tentativa_ip = TentativaAcesso.objects.get(escopo='ip', identificador='10.0.0.10')
        self.assertEqual(tentativa_ip.falhas, 3)
        self.assertIsNone(tentativa_ip.bloqueado_ate)

    def test_mensagem_igual_para_usuario_inexistente_e_senha_errada(self):
        resposta_usuario = self.tentar('alvo_login', 'errada')
        resposta_inexistente = self.tentar('nao_existe_login', 'errada')
        self.assertEqual(
            self.mensagens(resposta_usuario),
            self.mensagens(resposta_inexistente),
        )
        self.assertIn('Usuário ou senha inválidos.', self.mensagens(resposta_usuario))

    def test_usuario_inativo_recebe_mesma_mensagem_generica(self):
        resposta = self.tentar('inativo_login', 'SenhaCorreta2026!')
        self.assertEqual(resposta.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertIn('Usuário ou senha inválidos.', self.mensagens(resposta))

    def test_ip_tem_limite_maior_e_bloqueia_outros_usuarios(self):
        for indice in range(19):
            self.tentar(f'fantasma_{indice}', 'errada', ip='10.0.0.20')
        tentativa_ip = TentativaAcesso.objects.get(escopo='ip', identificador='10.0.0.20')
        self.assertEqual(tentativa_ip.falhas, 19)
        self.assertIsNone(tentativa_ip.bloqueado_ate)
        self.assertRedirects(
            self.tentar('alvo_login', 'SenhaCorreta2026!', ip='10.0.0.20'),
            reverse('dashboard'),
        )
        self.client.logout()
        self.tentar('alvo_login', 'errada', ip='10.0.0.20')
        tentativa_ip.refresh_from_db()
        self.assertEqual(tentativa_ip.falhas, 19)
        self.assertIsNone(tentativa_ip.bloqueado_ate)
        self.tentar('alvo_login', 'errada', ip='10.0.0.20')
        tentativa_ip.refresh_from_db()
        self.assertEqual(tentativa_ip.falhas, 20)
        self.assertIsNotNone(tentativa_ip.bloqueado_ate)
        resposta = self.tentar('outro_login', 'SenhaCorreta2026!', ip='10.0.0.20')
        self.assertEqual(resposta.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertContains(resposta, 'Muitas tentativas')

    def test_usuario_bloqueado_nao_escapa_por_outro_ip(self):
        for _ in range(5):
            self.tentar('alvo_login', 'errada', ip='10.0.0.40')
        resposta = self.tentar('alvo_login', 'SenhaCorreta2026!', ip='10.0.0.41')
        self.assertEqual(resposta.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertContains(resposta, 'Muitas tentativas')

    def test_x_forwarded_for_forjado_e_ignorado_sem_proxy_confiavel(self):
        self.tentar(
            'alvo_login', 'errada', ip='10.0.0.30',
            extra={'HTTP_X_FORWARDED_FOR': '203.0.113.9'},
        )
        tentativa = TentativaAcesso.objects.get(escopo='ip')
        self.assertEqual(tentativa.identificador, '10.0.0.30')

    @override_settings(TRUSTED_PROXIES=['10.0.0.30'])
    def test_x_forwarded_for_e_usado_por_proxy_confiavel(self):
        self.tentar(
            'alvo_login', 'errada', ip='10.0.0.30',
            extra={'HTTP_X_FORWARDED_FOR': '203.0.113.9'},
        )
        tentativa = TentativaAcesso.objects.get(escopo='ip')
        self.assertEqual(tentativa.identificador, '203.0.113.9')

    def test_admin_desbloqueia_tentativa(self):
        tentativa = TentativaAcesso.objects.create(
            escopo='usuario', identificador='alvo_login', falhas=5,
            bloqueado_ate=timezone.now() + timedelta(minutes=15),
            ultima_falha=timezone.now(),
        )
        self.client.force_login(self.superadmin)
        resposta = self.client.post(reverse('admin:usuarios_tentativaacesso_changelist'), {
            'action': 'desbloquear',
            '_selected_action': [tentativa.pk],
        })
        self.assertEqual(resposta.status_code, 302)
        tentativa.refresh_from_db()
        self.assertEqual(tentativa.falhas, 0)
        self.assertIsNone(tentativa.bloqueado_ate)

    def test_comando_limpa_registros_antigos(self):
        antiga = TentativaAcesso.objects.create(
            escopo='usuario', identificador='antiga', falhas=2,
            ultima_falha=timezone.now() - timedelta(days=31),
        )
        recente = TentativaAcesso.objects.create(
            escopo='usuario', identificador='recente', falhas=2,
            ultima_falha=timezone.now(),
        )
        saida = StringIO()
        call_command('limpar_tentativas_login', '--dias', '30', stdout=saida)
        self.assertFalse(TentativaAcesso.objects.filter(pk=antiga.pk).exists())
        self.assertTrue(TentativaAcesso.objects.filter(pk=recente.pk).exists())
        self.assertIn('1', saida.getvalue())

    def test_comando_rejeita_dias_zero_ou_negativo(self):
        for dias in ('0', '-1'):
            with self.subTest(dias=dias), self.assertRaises(CommandError):
                call_command('limpar_tentativas_login', '--dias', dias)

    def test_comando_rejeita_dias_nao_inteiro(self):
        with self.assertRaises(CommandError):
            call_command('limpar_tentativas_login', '--dias', 'abc')

    def test_comando_preserva_bloqueio_ativo_mesmo_com_registro_antigo(self):
        ativa = TentativaAcesso.objects.create(
            escopo='usuario', identificador='bloqueada_antiga', falhas=5,
            bloqueado_ate=timezone.now() + timedelta(hours=1),
            ultima_falha=timezone.now() - timedelta(days=31),
        )
        expirada = TentativaAcesso.objects.create(
            escopo='usuario', identificador='bloqueada_expirada', falhas=5,
            bloqueado_ate=timezone.now() - timedelta(hours=1),
            ultima_falha=timezone.now() - timedelta(days=31),
        )
        sem_falha = TentativaAcesso.objects.create(
            escopo='usuario', identificador='sem_falha_antiga',
        )
        TentativaAcesso.objects.filter(pk=sem_falha.pk).update(
            criado_em=timezone.now() - timedelta(days=31),
        )

        saida = StringIO()
        call_command('limpar_tentativas_login', '--dias', '30', stdout=saida)

        self.assertTrue(TentativaAcesso.objects.filter(pk=ativa.pk).exists())
        self.assertFalse(TentativaAcesso.objects.filter(pk=expirada.pk).exists())
        self.assertFalse(TentativaAcesso.objects.filter(pk=sem_falha.pk).exists())

    def test_admin_lista_bloqueios(self):
        self.assertIn('bloqueado_ate', TentativaAcessoAdmin.list_display)
        self.assertIn('desbloquear', TentativaAcessoAdmin.actions)


class PermissoesPorPerfilTests(TestCase):
    def test_recepcao_recebe_somente_as_novas_capacidades(self):
        recepcao = Usuario(perfil='recepcionista')
        self.assertTrue(recepcao.pode_cadastrar_pacientes())
        self.assertTrue(recepcao.pode_analisar_vinculos())
        self.assertTrue(recepcao.pode_gerenciar_parceiros())
        self.assertTrue(recepcao.pode_acessar_financeiro())
        self.assertTrue(recepcao.pode_gerenciar_financeiro())
        self.assertTrue(recepcao.pode_gerar_relatorios())
        self.assertFalse(recepcao.is_admin())
        self.assertFalse(recepcao.is_profissional())

    def test_profissional_mantem_apenas_relatorios_entre_as_capacidades_administrativas(self):
        profissional = Usuario(perfil='profissional')
        self.assertTrue(profissional.pode_gerar_relatorios())
        self.assertFalse(profissional.pode_cadastrar_pacientes())
        self.assertFalse(profissional.pode_analisar_vinculos())
        self.assertFalse(profissional.pode_gerenciar_parceiros())
        self.assertFalse(profissional.pode_acessar_financeiro())
        self.assertFalse(profissional.pode_gerenciar_financeiro())

    def test_admin_e_master_mantem_todas_as_capacidades(self):
        for perfil in ['admin', 'master']:
            with self.subTest(perfil=perfil):
                usuario = Usuario(perfil=perfil)
                self.assertTrue(usuario.pode_cadastrar_pacientes())
                self.assertTrue(usuario.pode_analisar_vinculos())
                self.assertTrue(usuario.pode_gerenciar_parceiros())
                self.assertTrue(usuario.pode_acessar_financeiro())
                self.assertTrue(usuario.pode_gerenciar_financeiro())
                self.assertTrue(usuario.pode_gerar_relatorios())
