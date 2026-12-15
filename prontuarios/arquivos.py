import os
import uuid
import zipfile

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.files.storage import FileSystemStorage, Storage
from PIL import Image


def _usar_s3():
    return os.getenv('PRIVATE_STORAGE_BACKEND', 'local').strip().lower() == 's3'


def _endpoint_s3():
    """Endpoint do R2 limpo: sem espaços, aspas nem sinais de < >.

    O guia de deploy mostra o formato ``https://<ACCOUNT_ID>.r2...``;
    se o valor for colado no painel com os sinais, o boto3 recusa o
    endereço ("Invalid endpoint"). Eles nunca são válidos numa URL.
    """
    bruto = (os.getenv('S3_ENDPOINT') or '').strip().strip('\'"')
    bruto = bruto.replace('<', '').replace('>', '').strip()
    return bruto or None


_s3_backend = None


def _storage_s3():
    """Instancia (uma vez) o backend S3/R2 usado pelos arquivos privados."""
    global _s3_backend
    if _s3_backend is None:
        obrigatorias = ('S3_BUCKET_NAME', 'S3_ACCESS_KEY_ID', 'S3_SECRET_ACCESS_KEY')
        faltando = [nome for nome in obrigatorias if not os.getenv(nome)]
        if faltando:
            raise ImproperlyConfigured(
                'PRIVATE_STORAGE_BACKEND=s3 exige: ' + ', '.join(faltando)
            )
        from storages.backends.s3 import S3Storage

        _s3_backend = S3Storage(
            bucket_name=os.environ['S3_BUCKET_NAME'],
            access_key=os.environ['S3_ACCESS_KEY_ID'],
            secret_key=os.environ['S3_SECRET_ACCESS_KEY'],
            endpoint_url=_endpoint_s3(),
            region_name=os.getenv('S3_REGION', 'auto'),
            location=os.getenv('S3_PRIVATE_PREFIX', 'private').strip('/'),
            default_acl=None,
            querystring_auth=False,
            file_overwrite=False,
        )
    return _s3_backend


class PrivateFileStorage(Storage):
    """Arquivos privados: disco local (padrão) ou S3/R2.

    O caminho de importação é o mesmo usado pelos models, então nenhuma
    migração é necessária. Com ``PRIVATE_STORAGE_BACKEND=s3`` os arquivos vão
    para um bucket privado e continuam sendo servidos apenas pelas views do
    sistema — nunca por URL pública.

    O backend local é resolvido a cada operação para respeitar
    ``override_settings(PRIVATE_MEDIA_ROOT=...)`` nos testes.
    """

    def _backend(self):
        if _usar_s3():
            return _storage_s3()
        return FileSystemStorage(location=settings.PRIVATE_MEDIA_ROOT, base_url=None)

    def open(self, name, mode='rb'):
        return self._backend().open(name, mode)

    def save(self, name, content, max_length=None):
        return self._backend().save(name, content, max_length=max_length)

    def delete(self, name):
        return self._backend().delete(name)

    def exists(self, name):
        return self._backend().exists(name)

    def listdir(self, path):
        return self._backend().listdir(path)

    def size(self, name):
        return self._backend().size(name)

    @property
    def location(self):
        return self._backend().location

    def url(self, name):
        # Arquivos privados só saem pelas views com checagem de permissão.
        raise ValueError('This file is not accessible via a URL.')

    def path(self, name):
        return self._backend().path(name)

    def get_available_name(self, name, max_length=None):
        return self._backend().get_available_name(name, max_length=max_length)

    def generate_filename(self, filename):
        return self._backend().generate_filename(filename)

    def get_valid_name(self, name):
        return self._backend().get_valid_name(name)

    def get_accessed_time(self, name):
        return self._backend().get_accessed_time(name)

    def get_created_time(self, name):
        return self._backend().get_created_time(name)

    def get_modified_time(self, name):
        return self._backend().get_modified_time(name)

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
