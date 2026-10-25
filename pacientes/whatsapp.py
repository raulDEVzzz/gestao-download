from urllib.parse import quote

from django.conf import settings


def normalizar_numero_whatsapp(valor):
    digitos = ''.join(caractere for caractere in str(valor or '') if caractere.isdigit())
    digitos = digitos.lstrip('0')
    if len(digitos) in (10, 11):
        return f'55{digitos}'
    if len(digitos) in (12, 13) and digitos.startswith('55'):
        return digitos
    return None


def telefone_destinatario(paciente):
    for telefone in (paciente.telefone_responsavel, paciente.telefone):
        if normalizar_numero_whatsapp(telefone):
            return telefone
    return ''


def numero_destinatario(paciente):
    return normalizar_numero_whatsapp(telefone_destinatario(paciente))


def mensagem_aniversario(paciente):
    mensagem = getattr(settings, 'WHATSAPP_MENSAGEM_ANIVERSARIO', '')
    mensagem = mensagem.replace('{nome}', paciente.nome)
    return mensagem.replace('{entidade}', settings.ENTIDADE_NOME)


def link_whatsapp(paciente):
    numero = numero_destinatario(paciente)
    if not numero:
        return None
    return f'https://wa.me/{numero}?text={quote(mensagem_aniversario(paciente))}'
