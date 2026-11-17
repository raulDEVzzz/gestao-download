import unicodedata


def normalizar_texto(valor):
    texto = unicodedata.normalize('NFKD', str(valor or ''))
    return ''.join(caractere for caractere in texto if not unicodedata.combining(caractere)).casefold()


def normalizar_telefone(valor):
    digitos = ''.join(caractere for caractere in str(valor or '') if caractere.isdigit())
    if len(digitos) == 11:
        return f'({digitos[:2]}) {digitos[2:7]}-{digitos[7:]}'
    if len(digitos) == 10:
        return f'({digitos[:2]}) {digitos[2:6]}-{digitos[6:]}'
    return ''
