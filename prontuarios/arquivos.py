import os
import uuid
import zipfile

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.storage import FileSystemStorage
from PIL import Image


class PrivateFileStorage(FileSystemStorage):
    def __init__(self):
        super().__init__(base_url=None)

    @property
    def base_location(self):
        return settings.PRIVATE_MEDIA_ROOT

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    @property
    def base_url(self):
        return None

    def deconstruct(self):
        return ('prontuarios.arquivos.PrivateFileStorage', [], {})


def caminho_anexo(instance, filename):
    extensao = os.path.splitext(filename)[1].lower().lstrip('.')
    return f'prontuarios/{instance.prontuario.paciente_id}/{uuid.uuid4().hex}.{extensao}'


def _extensao(arquivo):
    return os.path.splitext(arquivo.name)[1].lower().lstrip('.')


FORMATOS_POR_EXTENSAO = {
    'png': {'PNG'},
    'jpg': {'JPEG'},
    'jpeg': {'JPEG'},
    'webp': {'WEBP'},
}


def _validar_pdf(arquivo):
    if arquivo.read(4) != b'%PDF':
        raise ValidationError('O arquivo não é um PDF válido.')


def _validar_imagem(arquivo, extensao):
    max_pixels = getattr(settings, 'ANEXO_MAX_PIXELS', 50 * 1000 * 1000)
    try:
        imagem = Image.open(arquivo)
        if imagem.width * imagem.height > max_pixels:
            raise ValidationError(
                f'A imagem excede o limite de {max_pixels} pixels.'
            )
        if imagem.format not in FORMATOS_POR_EXTENSAO[extensao]:
            raise ValidationError(
                'O conteúdo do arquivo não corresponde à extensão informada.'
            )
        imagem.verify()
    except Image.DecompressionBombError:
        raise ValidationError('A imagem tem dimensões excessivas.')
    except (OSError, ValueError, SyntaxError):
        raise ValidationError('A imagem está corrompida ou inválida.')


def _validar_documento(arquivo, extensao):
    if not zipfile.is_zipfile(arquivo):
        raise ValidationError('O documento não é um arquivo válido.')
    try:
        arquivo.seek(0)
        with zipfile.ZipFile(arquivo) as pacote:
            nomes = set(pacote.namelist())
    except zipfile.BadZipFile:
        raise ValidationError('O documento não é um arquivo válido.')
    if extensao == 'docx' and 'word/document.xml' not in nomes:
        raise ValidationError('O arquivo não é um DOCX válido.')
    if extensao == 'odt' and not {'content.xml', 'mimetype'}.issubset(nomes):
        raise ValidationError('O arquivo não é um ODT válido.')


def validar_arquivo(arquivo):
    extensao = _extensao(arquivo)
    if extensao not in settings.ANEXO_EXTENSOES:
        raise ValidationError('Formato de arquivo não permitido.')
    if arquivo.size > settings.ANEXO_MAX_BYTES:
        raise ValidationError('O arquivo deve ter no máximo 10 MB.')
    if arquivo.size == 0:
        raise ValidationError('O arquivo está vazio.')
    posicao = arquivo.tell()
    arquivo.seek(0)
    try:
        if extensao == 'pdf':
            _validar_pdf(arquivo)
        elif extensao in {'png', 'jpg', 'jpeg', 'webp'}:
            _validar_imagem(arquivo, extensao)
        else:
            _validar_documento(arquivo, extensao)
    finally:
        arquivo.seek(posicao)
    return settings.ANEXO_CONTENT_TYPES[extensao]
