import unicodedata


def normalizar_texto(valor):
    texto = unicodedata.normalize('NFKD', str(valor or ''))
    return ''.join(caractere for caractere in texto if not unicodedata.combining(caractere)).casefold()


def somente_digitos(valor):
    """Remove toda pontuação, mantendo apenas os dígitos.

    Usado na busca por CPF/CNPJ para que ``11144477735`` encontre o valor
    armazenado como ``111.444.777-35``.
    """
    return ''.join(caractere for caractere in str(valor or '') if caractere.isdigit())


def normalizar_telefone(valor):
    digitos = ''.join(caractere for caractere in str(valor or '') if caractere.isdigit())
    if len(digitos) == 11:
        return f'({digitos[:2]}) {digitos[2:7]}-{digitos[7:]}'
    if len(digitos) == 10:
        return f'({digitos[:2]}) {digitos[2:6]}-{digitos[6:]}'
    return ''
