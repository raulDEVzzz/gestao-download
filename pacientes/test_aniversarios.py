from datetime import date, timedelta
from unittest.mock import patch
from urllib.parse import quote

from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from usuarios.models import Usuario

from .models import Paciente, RegistroLembreteAniversario
from .views import _aniversariantes
from .whatsapp import link_whatsapp, mensagem_aniversario, normalizar_numero_whatsapp


def data_no_dia(dia):
    # 2012 é bissexto, então 29/02 também é representável.
    ano = 2012 if (dia.month, dia.day) == (2, 29) else 2010
    return date(ano, dia.month, dia.day)


def dados_paciente(nome, nascimento, telefone='', telefone_responsavel=''):
    return dict(
        nome=nome,
        data_nascimento=nascimento,
        sexo='F',
        telefone=telefone,
        nome_responsavel='Responsável',
        parentesco_responsavel='Mãe',
        telefone_responsavel=telefone_responsavel,
    )


class TelefoneWhatsAppTests(SimpleTestCase):
    def test_normaliza_celular_com_mascara(self):
        self.assertEqual(normalizar_numero_whatsapp('(43) 99999-9999'), '5543999999999')

    def test_numero_com_pais_nao_duplica_55(self):
        for valor in ['5543999999999', '+55 (43) 99999-9999', '55 43 99999-9999']:
            self.assertEqual(normalizar_numero_whatsapp(valor), '5543999999999')

    def test_remove_zeros_a_esquerda(self):
        self.assertEqual(normalizar_numero_whatsapp('0043999999999'), '5543999999999')

    def test_fixo_recebe_codigo_do_pais(self):
        self.assertEqual(normalizar_numero_whatsapp('(43) 3333-4444'), '554333334444')

    def test_telefone_invalido_retorna_none(self):
        for valor in ['', None, '123', '123456789012', '9999999999999']:
            self.assertIsNone(normalizar_numero_whatsapp(valor))


@override_settings(
    WHATSAPP_MENSAGEM_ANIVERSARIO='Olá, {nome}! Feliz aniversário da {entidade}.',
    ENTIDADE_NOME='DownLoAd',
)
class LinkWhatsAppTests(TestCase):
    def test_responsavel_tem_prioridade(self):
        paciente = Paciente.objects.create(**dados_paciente(
            'Ana', date(2010, 1, 1),
            telefone='(43) 98888-8888', telefone_responsavel='(43) 99999-9999',
        ))
        self.assertEqual(
            link_whatsapp(paciente),
            f'https://wa.me/5543999999999?text={quote(mensagem_aniversario(paciente))}',
        )

    def test_usa_telefone_do_paciente_quando_responsavel_nao_tem_numero_valido(self):
        paciente = Paciente.objects.create(**dados_paciente(
            'Bia', date(2010, 1, 1),
            telefone='(43) 98888-8888', telefone_responsavel='123',
        ))
        self.assertIn('https://wa.me/5543988888888?text=', link_whatsapp(paciente))

    def test_telefone_invalido_nao_gera_link(self):
        paciente = Paciente.objects.create(**dados_paciente('Caio', date(2010, 1, 1), telefone='123'))
        self.assertIsNone(link_whatsapp(paciente))

    def test_link_contem_mensagem_codificada_sem_dado_clinico(self):
        paciente = Paciente.objects.create(
            **dados_paciente('Davi', date(2010, 1, 1), telefone_responsavel='(43) 99999-9999'),
            diagnostico='DIAGNOSTICO_SIGILOSO',
            alergias='ALERGIA_SIGILOSA',
            medicamentos='MEDICAMENTO_SIGILOSO',
        )
        link = link_whatsapp(paciente)
        self.assertIn(quote('Olá, Davi! Feliz aniversário da DownLoAd.'), link)
        for segredo in ['DIAGNOSTICO_SIGILOSO', 'ALERGIA_SIGILOSA', 'MEDICAMENTO_SIGILOSO']:
            self.assertNotIn(segredo, link)


@override_settings(
    WHATSAPP_MENSAGEM_ANIVERSARIO='Olá, {nome}! Feliz aniversário da {entidade}.',
    ENTIDADE_NOME='DownLoAd',
)
class AniversariosTests(TestCase):
    def setUp(self):
        self.hoje = timezone.localdate()
        self.admin = Usuario.objects.create_user(username='admin_aniv', perfil='admin')
        self.profissional = Usuario.objects.create_user(username='prof_aniv', perfil='profissional')
        self.outro_profissional = Usuario.objects.create_user(username='prof_outro_aniv', perfil='profissional')
        self.recepcao = Usuario.objects.create_user(username='recep_aniv', perfil='recepcionista')

        self.paciente = Paciente.objects.create(**dados_paciente(
            'Paciente Vinculado', data_no_dia(self.hoje), telefone_responsavel='(43) 99999-9999',
        ))
        self.paciente.profissionais.add(self.profissional)

        self.paciente_outro = Paciente.objects.create(**dados_paciente(
            'Paciente De Outro Profissional', data_no_dia(self.hoje), telefone_responsavel='(43) 98888-8888',
        ))
        self.paciente_outro.profissionais.add(self.outro_profissional)

        self.paciente_sem_telefone = Paciente.objects.create(**dados_paciente(
            'Paciente Sem Telefone', data_no_dia(self.hoje), telefone='123',
        ))
        self.paciente_sem_telefone.profissionais.add(self.profissional)

        self.arquivado = Paciente.objects.create(**dados_paciente(
            'Paciente Arquivado', data_no_dia(self.hoje), telefone_responsavel='(43) 99999-9999',
        ), ativo=False)
        self.arquivado.profissionais.add(self.profissional)

    def test_dashboard_mostra_link_apenas_com_telefone_valido(self):
        self.client.force_login(self.profissional)
        resposta = self.client.get(reverse('dashboard'))
        self.assertContains(resposta, 'https://wa.me/5543999999999?text=')
        self.assertContains(resposta, 'target="_blank"')
        self.assertContains(resposta, 'rel="noopener noreferrer"')
        self.assertContains(resposta, 'Sem telefone válido para WhatsApp.')
        self.assertContains(resposta, 'Paciente Sem Telefone')
        self.assertNotContains(resposta, 'Paciente De Outro Profissional')
        self.assertNotContains(resposta, 'Paciente Arquivado')

    def test_aniversarios_respeitam_escopo_do_profissional_e_do_admin(self):
        self.client.force_login(self.profissional)
        resposta = self.client.get(reverse('aniversarios'))
        self.assertContains(resposta, 'Paciente Vinculado')
        self.assertNotContains(resposta, 'Paciente De Outro Profissional')
        self.assertNotContains(resposta, 'Paciente Arquivado')

        self.client.force_login(self.recepcao)
        self.assertContains(self.client.get(reverse('aniversarios')), 'Paciente De Outro Profissional')

        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse('aniversarios')), 'Paciente De Outro Profissional')

    def test_filtro_de_7_e_30_dias(self):
        dia_futuro = self.hoje + timedelta(days=20)
        paciente_futuro = Paciente.objects.create(**dados_paciente(
            'Paciente Vinte Dias', data_no_dia(dia_futuro), telefone_responsavel='(43) 99999-9999',
        ))
        paciente_futuro.profissionais.add(self.profissional)

        self.client.force_login(self.profissional)
        resposta = self.client.get(reverse('aniversarios'))
        self.assertNotContains(resposta, 'Paciente Vinte Dias')
        resposta = self.client.get(reverse('aniversarios'), {'periodo': '30'})
        self.assertContains(resposta, 'Paciente Vinte Dias')
        self.assertContains(resposta, 'Paciente Vinculado')
        self.assertNotContains(resposta, 'Paciente Arquivado')

    def test_marcar_como_enviado_cria_um_unico_registro(self):
        self.client.force_login(self.profissional)
        url = reverse('registrar_lembrete', args=[self.paciente.pk])
        resposta = self.client.post(url, {'next': reverse('dashboard')})
        self.assertRedirects(resposta, reverse('dashboard'))
        registro = RegistroLembreteAniversario.objects.get()
        self.assertEqual(registro.paciente, self.paciente)
        self.assertEqual(registro.ano, self.hoje.year)
        self.assertEqual(registro.canal, 'whatsapp')
        self.assertEqual(registro.telefone_usado, '5543999999999')
        self.assertEqual(registro.enviado_por, self.profissional)

        resposta = self.client.post(url, {'next': reverse('dashboard')}, follow=True)
        self.assertEqual(RegistroLembreteAniversario.objects.count(), 1)
        self.assertContains(resposta, 'já registrado')

    def test_marcar_exige_post(self):
        self.client.force_login(self.profissional)
        url = reverse('registrar_lembrete', args=[self.paciente.pk])
        self.assertEqual(self.client.get(url).status_code, 405)

    def test_nao_marca_paciente_fora_do_escopo_nem_arquivado(self):
        self.client.force_login(self.profissional)
        self.assertEqual(
            self.client.post(reverse('registrar_lembrete', args=[self.paciente_outro.pk])).status_code, 404,
        )
        self.assertEqual(
            self.client.post(reverse('registrar_lembrete', args=[self.arquivado.pk])).status_code, 404,
        )
        self.assertFalse(RegistroLembreteAniversario.objects.exists())

    def test_nao_marca_paciente_sem_telefone_valido(self):
        self.client.force_login(self.profissional)
        resposta = self.client.post(
            reverse('registrar_lembrete', args=[self.paciente_sem_telefone.pk]),
            {'next': reverse('dashboard')},
            follow=True,
        )
        self.assertContains(resposta, 'não possui telefone válido')
        self.assertFalse(RegistroLembreteAniversario.objects.exists())

    def test_aniversarios_exige_login(self):
        self.assertEqual(self.client.get(reverse('aniversarios')).status_code, 302)
        self.assertEqual(
            self.client.post(reverse('registrar_lembrete', args=[self.paciente.pk])).status_code, 302,
        )


class Aniversario29FevereiroTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(
            username='admin_29_fevereiro', perfil='admin',
        )
        cls.paciente = Paciente.objects.create(**dados_paciente(
            'Nascido em 29 de fevereiro', date(2000, 2, 29),
            telefone_responsavel='(43) 99999-9999',
        ))

    def test_em_28_02_de_ano_nao_bissexto(self):
        with patch('django.utils.timezone.localdate', return_value=date(2026, 2, 28)):
            self.assertTrue(self.paciente.aniversario_hoje())
            self.assertTrue(self.paciente.aniversario_esta_semana())
            self.assertEqual(self.paciente.idade(), 26)

    def test_em_29_02_de_ano_bissexto(self):
        with patch('django.utils.timezone.localdate', return_value=date(2028, 2, 29)):
            self.assertTrue(self.paciente.aniversario_hoje())
            self.assertTrue(self.paciente.aniversario_esta_semana())
            self.assertEqual(self.paciente.idade(), 28)

    def test_nao_e_aniversario_em_01_03(self):
        with patch('django.utils.timezone.localdate', return_value=date(2026, 3, 1)):
            self.assertFalse(self.paciente.aniversario_hoje())
            self.assertFalse(self.paciente.aniversario_esta_semana())
            self.assertEqual(self.paciente.idade(), 26)

    def test_idade_avanca_na_data_da_politica(self):
        with patch('django.utils.timezone.localdate', return_value=date(2026, 2, 27)):
            self.assertEqual(self.paciente.idade(), 25)
        with patch('django.utils.timezone.localdate', return_value=date(2026, 2, 28)):
            self.assertEqual(self.paciente.idade(), 26)
        with patch('django.utils.timezone.localdate', return_value=date(2026, 3, 1)):
            self.assertEqual(self.paciente.idade(), 26)

    def test_consulta_inclui_29_02_em_28_02(self):
        with patch('django.utils.timezone.localdate', return_value=date(2026, 2, 28)):
            itens = _aniversariantes(self.admin, 7)
        self.assertEqual([item['paciente'] for item in itens], [self.paciente])
        self.assertEqual(itens[0]['data'], date(2026, 2, 28))
        self.assertTrue(itens[0]['hoje'])

        with patch('django.utils.timezone.localdate', return_value=date(2028, 2, 29)):
            itens = _aniversariantes(self.admin, 7)
        self.assertEqual([item['paciente'] for item in itens], [self.paciente])
        self.assertEqual(itens[0]['data'], date(2028, 2, 29))

        with patch('django.utils.timezone.localdate', return_value=date(2026, 3, 1)):
            self.assertEqual(_aniversariantes(self.admin, 7), [])


class ConsultaAniversariantesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(
            username='admin_consulta_aniversarios', perfil='admin',
        )

    def test_paciente_fora_da_janela_nao_e_retornado(self):
        dentro = Paciente.objects.create(**dados_paciente(
            'Dentro da janela', date(2010, 6, 15),
            telefone_responsavel='(43) 99999-9999',
        ))
        Paciente.objects.create(**dados_paciente(
            'Fora da janela', date(2010, 6, 25),
            telefone_responsavel='(43) 99999-9999',
        ))

        with patch('django.utils.timezone.localdate', return_value=date(2026, 6, 15)):
            itens = _aniversariantes(self.admin, 7)

        self.assertEqual([item['paciente'] for item in itens], [dentro])

    def test_numero_de_queries_constante(self):
        for quantidade in (1, 10, 100):
            with self.subTest(quantidade=quantidade):
                Paciente.objects.all().delete()
                Paciente.objects.bulk_create([
                    Paciente(**dados_paciente(
                        f'Aniversariante {i}', date(2010, 6, 15),
                        telefone_responsavel='(43) 99999-9999',
                    ))
                    for i in range(quantidade)
                ])

                with (
                    patch('django.utils.timezone.localdate', return_value=date(2026, 6, 15)),
                    self.assertNumQueries(2),
                ):
                    itens = _aniversariantes(self.admin, 7)

                self.assertEqual(len(itens), quantidade)


class DashboardDataLocalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.profissional = Usuario.objects.create_user(
            username='prof_data_local', perfil='profissional',
        )
        cls.paciente = Paciente.objects.create(**dados_paciente(
            'Nascido em 29 de fevereiro', date(2000, 2, 29),
            telefone_responsavel='(43) 99999-9999',
        ))
        cls.paciente.profissionais.add(cls.profissional)

    def test_dashboard_usa_data_local_e_inclui_29_02_em_28_02(self):
        with patch('django.utils.timezone.localdate', return_value=date(2026, 2, 28)):
            self.client.force_login(self.profissional)
            resposta = self.client.get(reverse('dashboard'))

        self.assertEqual(resposta.context['hoje'], date(2026, 2, 28))
        self.assertContains(resposta, 'Nascido em 29 de fevereiro')
