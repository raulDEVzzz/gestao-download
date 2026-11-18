import os
import uuid
from io import BytesIO

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image, ImageOps

FOTO_MAX_BYTES = 5 * 1024 * 1024
FOTO_MAX_DIMENSAO = 4096
FOTO_MAX_PIXELS_PADRAO = 50 * 1000 * 1000
FOTO_QUALIDADE = 90
FOTO_EXTENSOES = {'jpg', 'jpeg', 'png', 'webp'}
FOTO_CONTENT_TYPES = {
    'jpg': 'image/jpeg',
    'jpeg': 'image/jpeg',
    'png': 'image/png',
    'webp': 'image/webp',
}
FOTO_FORMATOS = {
    'jpg': 'JPEG',
    'jpeg': 'JPEG',
    'png': 'PNG',
    'webp': 'WEBP',
}


def caminho_foto(instance, filename):
    extensao = os.path.splitext(filename)[1].lower().lstrip('.')
    return f'pacientes/fotos/{uuid.uuid4().hex}.{extensao}'


def _modo_sem_metadados(imagem):
    if imagem.mode in ('RGBA', 'LA'):
        return 'RGBA'
    if imagem.mode == 'P' and 'transparency' in imagem.info:
        return 'RGBA'
    return 'RGB'


def _opcoes_gravacao(formato):
    if formato == 'JPEG':
        return {'quality': FOTO_QUALIDADE, 'optimize': True}
    if formato == 'PNG':
        return {'optimize': True}
    return {'quality': FOTO_QUALIDADE}


def _max_pixels():
    return getattr(settings, 'FOTO_MAX_PIXELS', FOTO_MAX_PIXELS_PADRAO)


def _sanitizar_imagem(arquivo, extensao):
    """Reencoda a imagem sem EXIF/GPS e limita a dimensão máxima.

    A contagem de pixels é checada logo após a leitura do cabeçalho, antes de
    decodificar os dados, para evitar consumo excessivo de memória
    (decompression bombs). O limite vem de ``settings.FOTO_MAX_PIXELS``
    (padrão: 50 megapixels).

    Formatos: JPEG continua JPEG com qualidade 90; PNG e WEBP mantêm o
    formato original, e a transparência é preservada. GIF é recusado pela
    extensão. Imagens animadas (WEBP/PNG animados) são achatadas para o
    primeiro quadro, porque fotos de paciente são estáticas.
    """
    posicao = arquivo.tell()
    try:
        arquivo.seek(0)
        imagem = Image.open(arquivo)
        max_pixels = _max_pixels()
        if imagem.width * imagem.height > max_pixels:
            raise ValidationError(
                f'A foto excede o limite de {max_pixels} pixels '
                f'({imagem.width}x{imagem.height}).'
            )
        imagem.verify()
    except Image.DecompressionBombError:
        raise ValidationError('A foto tem dimensões excessivas.')
    except (OSError, ValueError, SyntaxError):
        raise ValidationError('A foto está corrompida ou inválida.')
    finally:
        arquivo.seek(posicao)

    try:
        arquivo.seek(0)
        imagem = Image.open(arquivo)
        imagem = ImageOps.exif_transpose(imagem)
        imagem.thumbnail(
            (FOTO_MAX_DIMENSAO, FOTO_MAX_DIMENSAO), Image.Resampling.LANCZOS,
        )
        modo = _modo_sem_metadados(imagem)
        if imagem.mode != modo:
            imagem = imagem.convert(modo)

        formato = FOTO_FORMATOS[extensao]
        if formato == 'JPEG' and modo == 'RGBA':
            # JPEG não tem canal alfa: achata sobre branco em vez de falhar.
            limpa = Image.new('RGB', imagem.size, (255, 255, 255))
            limpa.paste(imagem, mask=imagem.split()[-1])
        else:
            # Uma imagem nova não carrega info/EXIF/ICC da original.
            limpa = Image.new(modo, imagem.size)
            limpa.paste(imagem)

        buffer = BytesIO()
        limpa.save(buffer, format=formato, **_opcoes_gravacao(formato))
    except (OSError, ValueError, SyntaxError, TypeError):
        raise ValidationError('A foto está corrompida ou inválida.')
    finally:
        arquivo.seek(posicao)

    return SimpleUploadedFile(
        arquivo.name,
        buffer.getvalue(),
        content_type=FOTO_CONTENT_TYPES[extensao],
    )


def validar_foto(arquivo):
    """Valida e devolve uma cópia sanitizada da foto enviada."""
    extensao = os.path.splitext(arquivo.name)[1].lower().lstrip('.')
    if extensao not in FOTO_EXTENSOES:
        raise ValidationError('Formato de foto não permitido. Use JPG, JPEG, PNG ou WEBP.')
    if arquivo.size > FOTO_MAX_BYTES:
        raise ValidationError('A foto deve ter no máximo 5 MB.')
    if arquivo.size == 0:
        raise ValidationError('A foto está vazia.')
    return _sanitizar_imagem(arquivo, extensao)
