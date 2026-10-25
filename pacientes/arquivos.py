import os
import uuid

from django.core.exceptions import ValidationError
from PIL import Image

from prontuarios.arquivos import PrivateFileStorage

FOTO_MAX_BYTES = 5 * 1024 * 1024
FOTO_EXTENSOES = {'jpg', 'jpeg', 'png', 'webp'}
FOTO_CONTENT_TYPES = {
    'jpg': 'image/jpeg',
    'jpeg': 'image/jpeg',
    'png': 'image/png',
    'webp': 'image/webp',
}


def caminho_foto(instance, filename):
    extensao = os.path.splitext(filename)[1].lower().lstrip('.')
    return f'pacientes/fotos/{uuid.uuid4().hex}.{extensao}'


def validar_foto(arquivo):
    extensao = os.path.splitext(arquivo.name)[1].lower().lstrip('.')
    if extensao not in FOTO_EXTENSOES:
        raise ValidationError('Formato de foto não permitido. Use JPG, JPEG, PNG ou WEBP.')
    if arquivo.size > FOTO_MAX_BYTES:
        raise ValidationError('A foto deve ter no máximo 5 MB.')
    if arquivo.size == 0:
        raise ValidationError('A foto está vazia.')
    posicao = arquivo.tell()
    arquivo.seek(0)
    try:
        imagem = Image.open(arquivo)
        imagem.verify()
    except Exception:
        raise ValidationError('A foto está corrompida ou inválida.')
    finally:
        arquivo.seek(posicao)
    return FOTO_CONTENT_TYPES[extensao]
