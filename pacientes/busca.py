from core.texto import normalizar_texto


def pks_com_texto_normalizado(queryset, termo, *campos):
    termo_normalizado = normalizar_texto(termo)
    if not termo_normalizado:
        return []

    encontrados = []
    for linha in queryset.values_list('pk', *campos).iterator():
        pk, *valores = linha
        if any(termo_normalizado in normalizar_texto(valor) for valor in valores):
            encontrados.append(pk)
    return encontrados
