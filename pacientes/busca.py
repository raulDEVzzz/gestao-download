from core.texto import normalizar_texto, somente_digitos


def pks_com_texto_normalizado(queryset, termo, *campos, campos_documento=()):
    """Devolve os pks cujo texto normalizado contenha ``termo``.

    A normalização de acentos é feita em Python porque não é portável entre
    SQLite e PostgreSQL. ``campos_documento`` compara apenas os dígitos, para
    que CPF/CNPJ sejam encontrados com ou sem pontuação.
    """
    termo_normalizado = normalizar_texto(termo)
    if not termo_normalizado:
        return []

    termo_digitos = somente_digitos(termo)
    # Só compara documentos por dígitos quando o termo é numérico (com ou sem
    # pontuação). Assim "Maria 1" não passa a casar com todo CPF que tenha "1".
    buscar_por_digitos = bool(termo_digitos) and not any(
        caractere.isalpha() for caractere in termo
    )
    indices_documento = {
        indice for indice, campo in enumerate(campos) if campo in campos_documento
    }
    encontrados = []
    for linha in queryset.values_list('pk', *campos).iterator():
        pk, *valores = linha
        for indice, valor in enumerate(valores):
            if indice in indices_documento and buscar_por_digitos:
                if termo_digitos in somente_digitos(valor):
                    encontrados.append(pk)
                    break
            elif termo_normalizado in normalizar_texto(valor):
                encontrados.append(pk)
                break
    return encontrados
