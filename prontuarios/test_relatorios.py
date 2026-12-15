import base64
import re
import zlib
from datetime import date
from io import BytesIO
from zipfile import ZipFile

from django.test import Client, TestCase, override_settings
from django.urls import reverse

from auditoria.models import LogAuditoria
from pacientes.models import Paciente
from usuarios.models import Usuario

from .models import Prontuario


def _decodificar_stream(bruto):
    bruto = bruto.strip()
    tentativas = [bruto]
    if bruto.endswith(b'~>'):
        tentativas.insert(0, bruto[:-2])
    for valor in tentativas:
        for funcao in (
            lambda conteudo: zlib.decompress(conteudo),
            lambda conteudo: zlib.decompress(base64.a85decode(conteudo, adobe=False)),
        ):
            try:
                return funcao(valor)
            except Exception:
                continue
    return b''


def texto_pdf(conteudo):
    partes = [
        _decodificar_stream(bruto)
        for bruto in re.findall(rb'stream\r?\n(.*?)endstream', conteudo, re.S)
    ]
    texto = b'\n'.join(parte for parte in partes if parte).decode('latin-1', 'ignore')
    texto = re.sub(r'\\([0-7]{3})', lambda achado: chr(int(achado.group(1), 8)), texto)
    return texto.replace('\\\\', '\\').replace('\\(', '(').replace('\\)', ')')


def texto_visivel_pdf(conteudo):
    """Extrai apenas os textos desenhados (operadores Tj), sem comandos PDF."""
    texto = texto_pdf(conteudo).replace('\x97', '—')
    return ''.join(re.findall(r'\((.*?)\)\s*Tj', texto, re.S))


def texto_docx(conteudo):
    with ZipFile(BytesIO(conteudo)) as pacote:
        return '\n'.join(
            pacote.read(nome).decode('utf-8', 'ignore')
            for nome in pacote.namelist()
            if nome.startswith('word/') and nome.endswith('.xml')
        )


def partes_docx(conteudo):
    with ZipFile(BytesIO(conteudo)) as pacote:
        return pacote.namelist()


@override_settings(
    ENTIDADE_NOME='Entidade Teste',
    ENTIDADE_CNPJ='00.000.000/0001-00',
    ENTIDADE_ENDERECO='Rua Teste, 1',
    ENTIDADE_TELEFONE='(00) 0000-0000',
    ENTIDADE_EMAIL='contato@teste.org',
)
class RelatoriosTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(username='admin_rel', perfil='admin')
        cls.recepcao = Usuario.objects.create_user(username='recepcao_rel', perfil='recepcionista')
        cls.prof1 = Usuario.objects.create_user(username='prof1_rel', perfil='profissional')
        cls.prof2 = Usuario.objects.create_user(username='prof2_rel', perfil='profissional')
        cls.prof3 = Usuario.objects.create_user(username='prof3_rel', perfil='profissional')
        cls.fora = Usuario.objects.create_user(username='fora_rel', perfil='profissional')
        cls.paciente = Paciente.objects.create(nome='Paciente Relatorio', data_nascimento='2010-05-10', sexo='F')
        cls.paciente.profissionais.add(cls.prof1, cls.prof2, cls.prof3)
        cls.sem_registros = Paciente.objects.create(nome='Paciente Sem Registro', data_nascimento='2011-01-01', sexo='M')
        cls.sem_registros.profissionais.add(cls.prof1)
        cls.outro = Paciente.objects.create(nome='Outro Paciente', data_nascimento='2012-02-02', sexo='M')
        cls.outro.profissionais.add(cls.prof3)
        cls.registro1 = Prontuario.objects.create(
            paciente=cls.paciente, profissional=cls.prof1, data_consulta='2026-01-01',
            queixa_principal='QUEIXA1', evolucao='TEXTO_PROF1', conduta='CONDUTA1',
            observacoes='OBS1', proxima_consulta='2026-02-01',
        )
        cls.registro2 = Prontuario.objects.create(
            paciente=cls.paciente, profissional=cls.prof2, data_consulta='2026-01-02',
            evolucao='TEXTO_PROF2', conduta='CONDUTA2',
        )
        cls.registro3 = Prontuario.objects.create(
            paciente=cls.paciente, profissional=cls.prof3, data_consulta='2026-01-03',
            evolucao='TEXTO_PROF3',
        )
        cls.registro_outro = Prontuario.objects.create(
            paciente=cls.outro, profissional=cls.prof3, data_consulta='2026-01-04',
            evolucao='SEGREDO_OCULTO',
        )

    def params(self, formato='pdf', **extras):
        dados = {'formato': formato, 'paciente': self.paciente.pk}
        dados.update(extras)
        return dados

    def test_formulario_lista_apenas_pacientes_atendidos_e_no_escopo(self):
        self.client.force_login(self.prof1)
        response = self.client.get(reverse('relatorios_prontuarios'))
        queryset = response.context['form'].fields['paciente'].queryset
        self.assertIn(self.paciente, queryset)
        self.assertNotIn(self.sem_registros, queryset)
        self.assertNotIn(self.outro, queryset)
        self.assertNotContains(response, self.sem_registros.nome)
        self.assertNotContains(response, self.outro.nome)
        self.assertNotContains(response, 'Todos os pacientes')

        self.client.force_login(self.admin)
        response = self.client.get(reverse('relatorios_prontuarios'))
        queryset = response.context['form'].fields['paciente'].queryset
        self.assertIn(self.paciente, queryset)
        self.assertIn(self.outro, queryset)
        self.assertNotIn(self.sem_registros, queryset)

        self.client.force_login(self.recepcao)
        response = self.client.get(reverse('relatorios_prontuarios'))
        queryset = response.context['form'].fields['paciente'].queryset
        self.assertIn(self.paciente, queryset)
        self.assertIn(self.outro, queryset)
        self.assertNotIn(self.sem_registros, queryset)

    def test_sem_paciente_invalido(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('relatorios_prontuarios'), {'formato': 'pdf'})
        self.assertEqual(response.status_code, 200)
        self.assertIn('paciente', response.context['form'].errors)
        self.assertNotIn('Content-Disposition', response)

    def test_get_nao_gera_relatorio_mesmo_com_filtros(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('relatorios_prontuarios'), self.params())
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('Content-Disposition', response)
        self.assertFalse(response.context['form'].is_bound)
        self.assertFalse(
            LogAuditoria.objects.filter(
                acao=LogAuditoria.ACAO_RELATORIO_GERADO,
            ).exists()
        )

    def test_post_exige_csrf_e_gera_arquivo_sem_dados_na_url(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)

        sem_token = client.post(reverse('relatorios_prontuarios'), self.params())
        self.assertEqual(sem_token.status_code, 403)

        pagina = client.get(reverse('relatorios_prontuarios'))
        self.assertContains(pagina, 'method="post"')
        self.assertContains(pagina, 'csrfmiddlewaretoken')
        token = pagina.context['csrf_token']

        resposta = client.post(
            reverse('relatorios_prontuarios'),
            {**self.params(), 'csrfmiddlewaretoken': str(token)},
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertTrue(resposta.content.startswith(b'%PDF'))
        self.assertEqual(resposta['Cache-Control'], 'private, no-store')
        self.assertNotIn('Location', resposta)

    def test_post_invalido_reexibe_formulario_com_dados_sem_redirecionar(self):
        self.client.force_login(self.admin)
        dados = self.params(inicio='2026-02-01', fim='2026-01-01')
        resposta = self.client.post(reverse('relatorios_prontuarios'), dados)
        self.assertEqual(resposta.status_code, 200)
        self.assertNotIn('Location', resposta)
        self.assertTrue(resposta.context['form'].is_bound)
        self.assertEqual(resposta.context['form'].data['inicio'], '2026-02-01')
        self.assertIn('fim', resposta.context['form'].errors)
        self.assertNotIn('Content-Disposition', resposta)

    def test_paciente_sem_prontuario_rejeitado_no_post(self):
        self.client.force_login(self.prof1)
        response = self.client.post(reverse('relatorios_prontuarios'), {
            'formato': 'pdf', 'paciente': self.sem_registros.pk,
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn('paciente', response.context['form'].errors)
        self.assertNotIn('Content-Disposition', response)

    def test_profissional_nao_gera_de_paciente_nao_vinculado(self):
        self.client.force_login(self.prof1)
        response = self.client.post(reverse('relatorios_prontuarios'), self.params(paciente=self.outro.pk))
        self.assertEqual(response.status_code, 200)
        self.assertIn('paciente', response.context['form'].errors)
        self.assertNotIn('Content-Disposition', response)
        self.assertNotContains(response, 'SEGREDO_OCULTO')

    def test_admin_gera_de_qualquer_paciente_atendido(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('relatorios_prontuarios'), self.params(paciente=self.outro.pk))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.startswith(b'%PDF'))
        self.assertIn('SEGREDO_OCULTO', texto_pdf(response.content))

    def test_dois_profissionais_trazem_os_dois_e_excluem_o_terceiro(self):
        self.client.force_login(self.admin)
        for formato in ['pdf', 'docx']:
            response = self.client.post(reverse('relatorios_prontuarios'), self.params(
                formato=formato, profissional=[self.prof1.pk, self.prof2.pk],
            ))
            self.assertEqual(response.status_code, 200)
            texto = texto_pdf(response.content) if formato == 'pdf' else texto_docx(response.content)
            self.assertIn('TEXTO_PROF1', texto)
            self.assertIn('TEXTO_PROF2', texto)
            self.assertNotIn('TEXTO_PROF3', texto)
            self.assertNotIn('SEGREDO_OCULTO', texto)

    def test_sem_selecao_inclui_todos_os_profissionais(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('relatorios_prontuarios'), self.params())
        texto = texto_pdf(response.content)
        for marcador in ['TEXTO_PROF1', 'TEXTO_PROF2', 'TEXTO_PROF3']:
            self.assertIn(marcador, texto)
        self.assertNotIn('SEGREDO_OCULTO', texto)

    def test_pdf_cabecalho_entidade_identificacao_e_rodape(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('relatorios_prontuarios'), self.params())
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.startswith(b'%PDF'))
        texto = texto_pdf(response.content)
        for valor in ['Entidade Teste', '00.000.000/0001-00', 'Rua Teste, 1', 'contato@teste.org']:
            self.assertIn(valor, texto)
        self.assertNotIn('(00) 0000-0000', texto)
        for valor in ['Paciente Relatorio', 'Nascimento', 'Idade', 'Responsável', 'Telefone', 'TEXTO_PROF1', 'CONDUTA1', 'OBS1']:
            self.assertIn(valor, texto)
        self.assertIn('Documento confidencial', texto)
        self.assertIn('admin_rel', texto)
        self.assertIn('1 de 1', texto)
        self.assertLess(texto.index('TEXTO_PROF1'), texto.index('TEXTO_PROF2'))
        self.assertLess(texto.index('TEXTO_PROF2'), texto.index('TEXTO_PROF3'))

    def test_relatorio_mantem_telefone_do_paciente_e_oculta_o_da_entidade(self):
        paciente = Paciente.objects.create(
            nome='Paciente Telefone', data_nascimento='2010-01-01', sexo='M',
            nome_responsavel='Responsavel Telefone', telefone='(00) 98888-7777',
        )
        paciente.profissionais.add(self.prof1)
        Prontuario.objects.create(
            paciente=paciente, profissional=self.prof1, data_consulta='2026-01-05',
            evolucao='TEXTO_TELEFONE',
        )
        self.client.force_login(self.admin)
        for formato in ['pdf', 'docx']:
            with self.subTest(formato=formato):
                response = self.client.post(reverse('relatorios_prontuarios'), self.params(
                    formato=formato, paciente=paciente.pk,
                ))
                self.assertEqual(response.status_code, 200)
                texto = texto_pdf(response.content) if formato == 'pdf' else texto_docx(response.content)
                self.assertIn('(00) 98888-7777', texto)
                self.assertNotIn('(00) 0000-0000', texto)

    def test_pdf_e_docx_incluem_queixa_principal(self):
        self.client.force_login(self.admin)
        for formato in ['pdf', 'docx']:
            response = self.client.post(reverse('relatorios_prontuarios'), self.params(formato=formato))
            self.assertEqual(response.status_code, 200)
            texto = texto_pdf(response.content) if formato == 'pdf' else texto_docx(response.content)
            self.assertIn('Queixa principal', texto)
            self.assertIn('QUEIXA1', texto)

    def test_pdf_com_evolucao_maior_que_uma_pagina_nao_levanta_layout_error(self):
        from .relatorios import gerar_pdf

        paciente = Paciente.objects.create(
            nome='Paciente Evolucao Longa', data_nascimento=date(2010, 1, 1), sexo='M',
        )
        paciente.profissionais.add(self.prof1)
        evolucao = '\n'.join(
            f'LINHA_{numero:03d} Evolução clínica extensa para testar a quebra de página.'
            for numero in range(1, 201)
        )
        registro = Prontuario.objects.create(
            paciente=paciente, profissional=self.prof1, data_consulta=date(2026, 3, 1),
            queixa_principal='QUEIXA_LONGA', evolucao=evolucao,
        )

        conteudo = gerar_pdf(paciente, [registro], self.admin)

        self.assertTrue(conteudo.startswith(b'%PDF'))
        texto = texto_pdf(conteudo)
        self.assertIn('QUEIXA_LONGA', texto)
        self.assertIn('LINHA_001', texto)
        self.assertIn('LINHA_200', texto)
        self.assertGreaterEqual(texto.count('Documento confidencial'), 2)

    def test_docx_cabecalho_entidade_logo_e_rodape(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('relatorios_prontuarios'), self.params(formato='docx'))
        self.assertEqual(response.status_code, 200)
        texto = texto_docx(response.content)
        for valor in ['Entidade Teste', '00.000.000/0001-00', 'Rua Teste, 1', 'contato@teste.org']:
            self.assertIn(valor, texto)
        self.assertNotIn('(00) 0000-0000', texto)
        for valor in ['Paciente Relatorio', 'TEXTO_PROF1', 'CONDUTA1', 'OBS1', 'Documento confidencial']:
            self.assertIn(valor, texto)
        self.assertIn('PAGE', texto)
        self.assertTrue(any(nome.startswith('word/media/') for nome in partes_docx(response.content)))

    def test_logo_padrao_dos_relatorios_e_copia_recortada(self):
        from PIL import Image

        from .relatorios import _logo_path

        caminho = _logo_path()
        self.assertIsNotNone(caminho)
        self.assertEqual(caminho.name, 'logo_equipe_relatorio.png')
        with Image.open(caminho) as imagem:
            self.assertEqual(imagem.size, (412, 443))

    def test_pdf_cabecalho_inclui_logo(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('relatorios_prontuarios'), self.params())
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'/Image', response.content)

    def test_docx_cabecalho_usa_tabela_sem_bordas_e_logo_2_5_cm(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('relatorios_prontuarios'), self.params(formato='docx'))
        self.assertEqual(response.status_code, 200)
        xml = texto_docx(response.content)
        self.assertIn('<w:tbl>', xml)
        self.assertIn('w:val="nil"', xml)
        self.assertIn('cy="900000"', xml)

    def test_sem_logo_nao_quebra(self):
        self.client.force_login(self.admin)
        with override_settings(ENTIDADE_LOGO='static/img/nao-existe.png'):
            for formato, assinatura in [('pdf', b'%PDF'), ('docx', b'PK')]:
                response = self.client.post(reverse('relatorios_prontuarios'), self.params(formato=formato))
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.content.startswith(assinatura))
            response = self.client.post(reverse('relatorios_prontuarios'), self.params(formato='docx'))
            self.assertFalse(any(nome.startswith('word/media/') for nome in partes_docx(response.content)))

    def test_csv_e_odt_rejeitados(self):
        self.client.force_login(self.admin)
        for formato in ['csv', 'odf', 'odt']:
            response = self.client.post(reverse('relatorios_prontuarios'), self.params(formato=formato))
            self.assertEqual(response.status_code, 200)
            self.assertIn('formato', response.context['form'].errors)
            self.assertNotIn('Content-Disposition', response)
        pagina = self.client.get(reverse('relatorios_prontuarios'))
        self.assertNotContains(pagina, 'CSV')
        self.assertNotContains(pagina, 'ODT')
        self.assertNotContains(pagina, 'value="csv"')

    def test_recepcao_gera_relatorios(self):
        self.client.force_login(self.recepcao)
        resposta = self.client.post(reverse('relatorios_prontuarios'), self.params())
        self.assertEqual(resposta.status_code, 200)
        self.assertTrue(resposta.content.startswith(b'%PDF'))
        self.assertIn('attachment;', resposta['Content-Disposition'])

    def test_pdf_separa_cada_consulta_com_cabecalho(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('relatorios_prontuarios'), self.params())
        texto = texto_visivel_pdf(response.content)
        self.assertEqual(texto.count('Consulta —'), 3)
        for valor in [
            'Consulta — 01/01/2026',
            'Consulta — 02/01/2026',
            'Consulta — 03/01/2026',
            'Paciente: Paciente Relatorio',
            'Profissional: prof1_rel',
            'Profissional: prof2_rel',
            'Profissional: prof3_rel',
        ]:
            self.assertIn(valor, texto)

    def test_docx_separa_cada_consulta_com_cabecalho(self):
        from docx import Document

        self.client.force_login(self.admin)
        response = self.client.post(reverse('relatorios_prontuarios'), self.params(formato='docx'))
        documento = Document(BytesIO(response.content))
        textos = [paragrafo.text for paragrafo in documento.paragraphs]
        self.assertEqual(sum('Consulta —' in texto for texto in textos), 3)
        for valor in [
            'Consulta — 01/01/2026',
            'Consulta — 02/01/2026',
            'Consulta — 03/01/2026',
        ]:
            self.assertIn(valor, textos)
        for profissional in ['prof1_rel', 'prof2_rel', 'prof3_rel']:
            self.assertTrue(any(
                'Paciente: Paciente Relatorio' in texto and f'Profissional: {profissional}' in texto
                for texto in textos
            ))

    def test_periodo_invertido_invalido(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('relatorios_prontuarios'), self.params(
            inicio='2026-02-01', fim='2026-01-01',
        ))
        self.assertEqual(response.status_code, 200)
        self.assertIn('fim', response.context['form'].errors)
        self.assertNotIn('Content-Disposition', response)

    def test_periodo_filtra_registros(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('relatorios_prontuarios'), self.params(inicio='2026-01-02'))
        texto = texto_pdf(response.content)
        self.assertNotIn('TEXTO_PROF1', texto)
        self.assertIn('TEXTO_PROF2', texto)
        self.assertIn('TEXTO_PROF3', texto)

    def test_nome_arquivo_sanitizado(self):
        paciente = Paciente.objects.create(nome='José / Teste', data_nascimento='2010-01-01', sexo='M')
        paciente.profissionais.add(self.prof1)
        Prontuario.objects.create(
            paciente=paciente, profissional=self.prof1, data_consulta='2026-01-05',
            evolucao='TEXTO_JOSE',
        )
        self.client.force_login(self.admin)
        for formato in ['pdf', 'docx']:
            response = self.client.post(reverse('relatorios_prontuarios'), self.params(
                formato=formato, paciente=paciente.pk,
            ))
            disposicao = response['Content-Disposition']
            self.assertRegex(
                disposicao,
                rf'^attachment; filename="relatorio_jose-teste_\d{{8}}\.{formato}"$',
            )

    def test_profissional_inativo_fora_das_opcoes(self):
        Usuario.objects.filter(pk=self.prof2.pk).update(ativo=False)
        self.client.force_login(self.admin)
        response = self.client.post(reverse('relatorios_prontuarios'), {'paciente': self.paciente.pk})
        queryset = response.context['form'].fields['profissional'].queryset
        self.assertIn(self.prof1, queryset)
        self.assertIn(self.prof3, queryset)
        self.assertNotIn(self.prof2, queryset)

    def test_profissional_com_is_active_falso_fora_das_opcoes(self):
        Usuario.objects.filter(pk=self.prof2.pk).update(is_active=False)
        self.client.force_login(self.admin)
        response = self.client.post(reverse('relatorios_prontuarios'), {'paciente': self.paciente.pk})
        queryset = response.context['form'].fields['profissional'].queryset
        self.assertIn(self.prof1, queryset)
        self.assertIn(self.prof3, queryset)
        self.assertNotIn(self.prof2, queryset)
