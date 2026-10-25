import re


def _digito_verificador_cpf(documento, tamanho):
    pesos = range(tamanho + 1, 1, -1)
    soma = sum(int(numero) * peso for numero, peso in zip(documento, pesos))
    resto = soma % 11
    return 0 if resto < 2 else 11 - resto


def _digito_verificador_cnpj(documento, tamanho):
    pesos = list(range(tamanho - 7, 1, -1)) + list(range(9, 1, -1))
    soma = sum(int(numero) * peso for numero, peso in zip(documento, pesos))
    resto = soma % 11
    return 0 if resto < 2 else 11 - resto


def cpf_valido(numeros):
    if len(numeros) != 11 or len(set(numeros)) == 1:
        return False
    for tamanho in (9, 10):
        if _digito_verificador_cpf(numeros, tamanho) != int(numeros[tamanho]):
            return False
    return True


def cnpj_valido(numeros):
    if len(numeros) != 14 or len(set(numeros)) == 1:
        return False
    for tamanho in (12, 13):
        if _digito_verificador_cnpj(numeros, tamanho) != int(numeros[tamanho]):
            return False
    return True


def documento_valido(valor):
    numeros = re.sub(r'\D', '', str(valor or ''))
    return (len(numeros) == 11 and cpf_valido(numeros)) or (
        len(numeros) == 14 and cnpj_valido(numeros)
    )


def normalizar_documento(valor):
    numeros = re.sub(r'\D', '', str(valor or ''))
    if len(numeros) == 11 and cpf_valido(numeros):
        return f'{numeros[:3]}.{numeros[3:6]}.{numeros[6:9]}-{numeros[9:]}'
    if len(numeros) == 14 and cnpj_valido(numeros):
        return f'{numeros[:2]}.{numeros[2:5]}.{numeros[5:8]}/{numeros[8:12]}-{numeros[12:]}'
    return None
