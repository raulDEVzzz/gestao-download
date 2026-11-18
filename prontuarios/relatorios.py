import logging
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from django.conf import settings
from django.utils import timezone
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm, mm
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    HRFlowable,
    KeepTogether,
    PageTemplate,
    Paragraph,
)

logger = logging.getLogger(__name__)


def _logo_path():
    valor = getattr(settings, 'ENTIDADE_LOGO', '')
    if not valor:
        return None
    caminho = Path(valor)
    if not caminho.is_absolute():
        caminho = Path(settings.BASE_DIR) / caminho
    return caminho if caminho.is_file() else None


def _dados_entidade():
    return [
        (rotulo, valor)
        for rotulo, valor in [
            ('CNPJ', settings.ENTIDADE_CNPJ),
            ('Endereço', settings.ENTIDADE_ENDERECO),
            ('Telefone', settings.ENTIDADE_TELEFONE),
            ('E-mail', settings.ENTIDADE_EMAIL),
        ]
        if valor
    ]


def _identificacao(paciente):
    return [
        ('Nome', paciente.nome),
        ('Nascimento', paciente.data_nascimento.strftime('%d/%m/%Y')),
        ('Idade', f'{paciente.idade()} anos'),
        ('Responsável', paciente.nome_responsavel or '—'),
        ('Telefone', paciente.telefone_responsavel or paciente.telefone or '—'),
    ]


def _titulo_consulta(registro):
    data = registro.data_consulta.strftime('%d/%m/%Y')
    if registro.hora_consulta:
        data = f'{data} às {registro.hora_consulta.strftime("%H:%M")}'
    return f'Consulta — {data}'


def _campos_registro(registro):
    return [
        ('Tipo', registro.get_tipo_consulta_display()),
        ('Queixa principal', registro.queixa_principal),
        ('Evolução', registro.evolucao),
        ('Evolução física', registro.evolucao_fisica),
        ('Evolução cognitiva', registro.evolucao_cognitiva),
        ('Evolução comportamental', registro.evolucao_comportamental),
        ('Conduta', registro.conduta),
        ('Próxima consulta', registro.proxima_consulta.strftime('%d/%m/%Y') if registro.proxima_consulta else ''),
        ('Observações', registro.observacoes),
    ]


class _CanvasNumerado(Canvas):
    def __init__(self, *args, rodape=None, **kwargs):
        self._rodape = rodape
        self._paginas = []
        super().__init__(*args, **kwargs)

    def showPage(self):
        self._paginas.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._paginas)
        for estado in self._paginas:
            self.__dict__.update(estado)
            self._rodape(self, total)
            super().showPage()
        super().save()


def _logo_largura(logo, altura):
    try:
        with Image.open(logo) as imagem:
            largura_px, altura_px = imagem.size
        return altura * largura_px / altura_px
    except (OSError, ValueError, ZeroDivisionError):
        logger.debug('Não foi possível medir a logo do relatório.', exc_info=True)
        return 0


def _medidas_cabecalho(logo):
    _, altura = A4
    x = 20 * mm
    topo = altura - 14 * mm
    altura_logo = 2.5 * cm
    largura_logo = _logo_largura(logo, altura_logo) if logo else 0
    texto_x = x + (largura_logo + 4 * mm if largura_logo else 0)
    y = topo
    if settings.ENTIDADE_NOME:
        y -= 13
    y -= 11 * len(_dados_entidade())
    base = min(topo - altura_logo, y) if largura_logo else y
    titulo_y = base - 10
    paciente_y = titulo_y - 13
    linha_y = paciente_y - 6
    return x, topo, altura_logo, largura_logo, texto_x, titulo_y, paciente_y, linha_y


def _desenhar_cabecalho(canvas, paciente, logo):
    largura, _ = A4
    x, topo, altura_logo, largura_logo, texto_x, titulo_y, paciente_y, linha_y = _medidas_cabecalho(logo)
    canvas.saveState()
    if largura_logo:
        try:
            canvas.drawImage(
                str(logo), x, topo - altura_logo,
                width=largura_logo, height=altura_logo,
                preserveAspectRatio=True, mask='auto',
            )
        except Exception:
            logger.debug('Falha ao desenhar a logo no PDF.', exc_info=True)
    y = topo
    if settings.ENTIDADE_NOME:
        canvas.setFont('Helvetica-Bold', 11)
        canvas.drawString(texto_x, y - 11, settings.ENTIDADE_NOME)
        y -= 13
    canvas.setFont('Helvetica', 8.5)
    for rotulo, valor in _dados_entidade():
        canvas.drawString(texto_x, y - 8.5, f'{rotulo}: {valor}')
        y -= 11
    canvas.setFont('Helvetica-Bold', 10)
    canvas.drawString(x, titulo_y, 'Relatório de registros clínicos')
    canvas.setFont('Helvetica', 9)
    canvas.drawString(x, paciente_y, f'Paciente: {paciente.nome}')
    canvas.setLineWidth(0.5)
    canvas.line(x, linha_y, largura - x, linha_y)
    canvas.restoreState()


def _desenhar_rodape(canvas, total, agora, usuario):
    largura, _ = A4
    x = 20 * mm
    canvas.saveState()
    canvas.setFont('Helvetica', 7)
    canvas.drawString(x, 30, 'Documento confidencial')
    canvas.drawString(
        x, 20,
        f'Gerado em {agora.strftime("%d/%m/%Y %H:%M")} por {usuario.nome_completo}',
    )
    canvas.drawRightString(largura - x, 30, f'Página {canvas.getPageNumber()} de {total}')
    canvas.restoreState()


def gerar_pdf(paciente, registros, usuario):
    estilos = getSampleStyleSheet()
    titulo_secao = ParagraphStyle(
        'TituloSecao', parent=estilos['Heading2'], fontSize=11, spaceAfter=4, keepWithNext=1,
    )
    cabecalho_consulta = ParagraphStyle(
        'CabecalhoConsulta', parent=estilos['Heading3'], fontSize=10, leading=13,
        textColor=colors.HexColor('#1f3a5f'), backColor=colors.HexColor('#e8eef7'),
        borderPadding=5, spaceBefore=0, spaceAfter=4,
    )
    identificacao_consulta = ParagraphStyle(
        'IdentificacaoConsulta', parent=estilos['BodyText'], fontSize=8.8, leading=11,
        textColor=colors.HexColor('#333333'), spaceAfter=4,
    )
    corpo = ParagraphStyle('Corpo', parent=estilos['BodyText'], fontSize=9, leading=12)

    elementos = [Paragraph('Identificação do paciente', titulo_secao)]
    for rotulo, valor in _identificacao(paciente):
        if valor:
            elementos.append(Paragraph(f'<b>{escape(rotulo)}:</b> {escape(str(valor))}', corpo))
    elementos.append(Paragraph('Registros clínicos', titulo_secao))
    if not registros:
        elementos.append(Paragraph('Nenhum registro encontrado para os filtros selecionados.', corpo))
    for registro in registros:
        cabecalho = [
            HRFlowable(
                width='100%', thickness=0.8, color=colors.HexColor('#9fb3c8'),
                spaceBefore=9, spaceAfter=7,
            ),
            Paragraph(escape(_titulo_consulta(registro)), cabecalho_consulta),
            Paragraph(
                f'<b>Paciente:</b> {escape(paciente.nome)}'
                f' &nbsp;&nbsp;&nbsp; <b>Profissional:</b> '
                f'{escape(registro.profissional.nome_completo)}',
                identificacao_consulta,
            ),
        ]
        campos = []
        for rotulo, valor in _campos_registro(registro):
            if valor:
                texto = escape(str(valor)).replace('\n', '<br/>')
                campos.append(Paragraph(f'<b>{escape(rotulo)}:</b> {texto}', corpo))
        if campos:
            # Somente o cabeçalho e o primeiro campo (curto, "Tipo") ficam juntos.
            # Os demais parágrafos precisam fluir entre páginas; envolvê-los em
            # KeepTogether faz o ReportLab levantar LayoutError quando um único
            # texto de evolução é maior que a área útil da página.
            cabecalho.append(campos.pop(0))
        elementos.append(KeepTogether(cabecalho))
        elementos.extend(campos)

    buffer = BytesIO()
    agora = timezone.localtime()
    logo = _logo_path()
    _, _, _, _, _, _, _, linha_y = _medidas_cabecalho(logo)

    def cabecalho(canvas, doc):
        _desenhar_cabecalho(canvas, paciente, logo)

    def rodape(canvas, total):
        _desenhar_rodape(canvas, total, agora, usuario)

    documento = BaseDocTemplate(
        buffer, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
        topMargin=A4[1] - linha_y + 6, bottomMargin=25 * mm,
        title=f'Relatório - {paciente.nome}',
    )
    quadro = Frame(documento.leftMargin, documento.bottomMargin, documento.width, documento.height, id='normal')
    documento.addPageTemplates([PageTemplate(id='relatorio', frames=[quadro], onPage=cabecalho)])
    documento.build(elementos, canvasmaker=lambda *args, **kwargs: _CanvasNumerado(*args, rodape=rodape, **kwargs))
    return buffer.getvalue()


def _campo_paginacao(paragrafo, instrucao):
    run = paragrafo.add_run()
    inicio = OxmlElement('w:fldChar')
    inicio.set(qn('w:fldCharType'), 'begin')
    texto = OxmlElement('w:instrText')
    texto.set(qn('xml:space'), 'preserve')
    texto.text = instrucao
    fim = OxmlElement('w:fldChar')
    fim.set(qn('w:fldCharType'), 'end')
    run._r.append(inicio)
    run._r.append(texto)
    run._r.append(fim)


def _sem_bordas(tabela):
    propriedades = tabela._tbl.tblPr
    for existente in propriedades.findall(qn('w:tblBorders')):
        propriedades.remove(existente)
    bordas = OxmlElement('w:tblBorders')
    for lado in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        elemento = OxmlElement(f'w:{lado}')
        elemento.set(qn('w:val'), 'nil')
        bordas.append(elemento)
    propriedades.insert_element_before(
        bordas,
        'w:shd', 'w:tblLayout', 'w:tblCellMar', 'w:tblLook',
        'w:tblCaption', 'w:tblDescription', 'w:tblPrChange',
    )


def _linha_inferior(paragrafo):
    propriedades = paragrafo._p.get_or_add_pPr()
    for existente in propriedades.findall(qn('w:pBdr')):
        propriedades.remove(existente)
    bordas = OxmlElement('w:pBdr')
    inferior = OxmlElement('w:bottom')
    inferior.set(qn('w:val'), 'single')
    inferior.set(qn('w:sz'), '6')
    inferior.set(qn('w:space'), '1')
    inferior.set(qn('w:color'), 'auto')
    bordas.append(inferior)
    propriedades.insert_element_before(
        bordas,
        'w:shd', 'w:tabs', 'w:suppressAutoHyphens', 'w:kinsoku', 'w:wordWrap',
        'w:overflowPunct', 'w:topLinePunct', 'w:autoSpaceDE', 'w:autoSpaceDN',
        'w:bidi', 'w:adjustRightInd', 'w:snapToGrid', 'w:spacing', 'w:ind',
        'w:contextualSpacing', 'w:mirrorIndents', 'w:suppressOverlap', 'w:jc',
        'w:textDirection', 'w:textAlignment', 'w:textboxTightWrap', 'w:outlineLvl',
        'w:divId', 'w:cnfStyle', 'w:rPr', 'w:sectPr', 'w:pPrChange',
    )


def _compacto(paragrafo):
    paragrafo.paragraph_format.space_before = Pt(0)
    paragrafo.paragraph_format.space_after = Pt(0)
    paragrafo.paragraph_format.line_spacing = 1


def _cabecalho_docx(secao, paciente, logo):
    cabecalho = secao.header
    for paragrafo in list(cabecalho.paragraphs):
        paragrafo._element.getparent().remove(paragrafo._element)
    tabela = cabecalho.add_table(rows=1, cols=2 if logo else 1, width=Cm(17))
    _sem_bordas(tabela)
    tabela.autofit = False
    if logo:
        tabela.columns[0].width = Cm(3.2)
        tabela.columns[1].width = Cm(13.8)
        celula_logo, celula_texto = tabela.rows[0].cells
        celula_logo.width = Cm(3.2)
        celula_texto.width = Cm(13.8)
        _compacto(celula_logo.paragraphs[0])
        try:
            celula_logo.paragraphs[0].add_run().add_picture(str(logo), height=Cm(2.5))
        except Exception:
            logger.debug('Falha ao desenhar a logo no DOCX.', exc_info=True)
    else:
        tabela.columns[0].width = Cm(17)
        celula_texto = tabela.rows[0].cells[0]
    if settings.ENTIDADE_NOME:
        nome = celula_texto.paragraphs[0]
        _compacto(nome)
        run = nome.add_run(settings.ENTIDADE_NOME)
        run.bold = True
        run.font.size = Pt(11)
        destinos = []
    else:
        _compacto(celula_texto.paragraphs[0])
        destinos = [celula_texto.paragraphs[0]]
    for rotulo, valor in _dados_entidade():
        paragrafo = destinos.pop(0) if destinos else celula_texto.add_paragraph()
        _compacto(paragrafo)
        run = paragrafo.add_run(f'{rotulo}: {valor}')
        run.font.size = Pt(8.5)
    titulo = cabecalho.add_paragraph()
    _compacto(titulo)
    titulo.paragraph_format.space_before = Pt(4)
    run = titulo.add_run('Relatório de registros clínicos')
    run.bold = True
    run.font.size = Pt(11)
    identificacao = cabecalho.add_paragraph()
    _compacto(identificacao)
    run = identificacao.add_run(f'Paciente: {paciente.nome}')
    run.font.size = Pt(9)
    linha = cabecalho.add_paragraph()
    _compacto(linha)
    linha.paragraph_format.space_before = Pt(2)
    _linha_inferior(linha)


def _altura_cabecalho_docx(logo):
    linhas = len(_dados_entidade())
    altura_texto = Cm(0.45) * linhas
    if settings.ENTIDADE_NOME:
        altura_texto += Cm(0.55)
    altura_bloco = max(Cm(2.9), altura_texto) if logo else altura_texto
    return Cm(0.8) + altura_bloco + Cm(1.3)


def _divisoria_docx(documento):
    paragrafo = documento.add_paragraph()
    _compacto(paragrafo)
    paragrafo.paragraph_format.space_before = Pt(10)
    paragrafo.paragraph_format.space_after = Pt(7)
    _linha_inferior(paragrafo)


def gerar_docx(paciente, registros, usuario):
    documento = Document()
    secao = documento.sections[0]
    secao.page_width = Cm(21)
    secao.page_height = Cm(29.7)
    logo = _logo_path()
    secao.top_margin = _altura_cabecalho_docx(logo)
    secao.bottom_margin = Cm(2)
    secao.left_margin = Cm(2)
    secao.right_margin = Cm(2)
    secao.header_distance = Cm(0.8)
    _cabecalho_docx(secao, paciente, logo)

    documento.add_heading('Identificação do paciente', level=2)
    for rotulo, valor in _identificacao(paciente):
        if valor:
            paragrafo = documento.add_paragraph()
            paragrafo.add_run(f'{rotulo}: ').bold = True
            paragrafo.add_run(str(valor))

    documento.add_heading('Registros clínicos', level=2)
    if not registros:
        documento.add_paragraph('Nenhum registro encontrado para os filtros selecionados.')
    for registro in registros:
        _divisoria_docx(documento)
        titulo = documento.add_heading(_titulo_consulta(registro), level=3)
        titulo.paragraph_format.keep_with_next = True
        identificacao = documento.add_paragraph()
        identificacao.add_run('Paciente: ').bold = True
        identificacao.add_run(paciente.nome)
        identificacao.add_run('    Profissional: ').bold = True
        identificacao.add_run(registro.profissional.nome_completo)
        identificacao.paragraph_format.keep_with_next = True
        for rotulo, valor in _campos_registro(registro):
            if valor:
                paragrafo = documento.add_paragraph()
                paragrafo.add_run(f'{rotulo}: ').bold = True
                paragrafo.add_run(str(valor))

    rodape = secao.footer.paragraphs[0]
    rodape.add_run('Documento confidencial')
    rodape.add_run(f' • Gerado em {timezone.localtime().strftime("%d/%m/%Y %H:%M")} por {usuario.nome_completo}')
    rodape.add_run(' • Página ')
    _campo_paginacao(rodape, 'PAGE')
    rodape.add_run(' de ')
    _campo_paginacao(rodape, 'NUMPAGES')

    buffer = BytesIO()
    documento.save(buffer)
    return buffer.getvalue()
