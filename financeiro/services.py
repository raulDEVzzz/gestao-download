from decimal import Decimal

from django.db.models import Sum

ZERO = Decimal('0.00')


def filtrar_periodo(queryset, inicio, fim):
    if inicio:
        queryset = queryset.filter(data__gte=inicio)
    if fim:
        queryset = queryset.filter(data__lte=fim)
    return queryset


def resumo_financeiro(contribuicoes, despesas, projetos, incluir_sem_projeto=True):
    recebidos = {
        linha['projeto']: linha['total']
        for linha in contribuicoes.values('projeto').annotate(total=Sum('valor'))
    }
    custos = {
        linha['projeto']: linha['total']
        for linha in despesas.values('projeto').annotate(total=Sum('valor'))
    }
    total_recebido = sum(recebidos.values(), ZERO)
    total_pago = sum(custos.values(), ZERO)

    linhas = []
    for projeto in projetos:
        recebido = recebidos.get(projeto.pk, ZERO)
        custo = custos.get(projeto.pk, ZERO)
        linhas.append({
            'projeto': projeto,
            'recebido': recebido,
            'custo': custo,
            'saldo': recebido - custo,
        })

    if incluir_sem_projeto:
        recebido = recebidos.get(None, ZERO)
        custo = custos.get(None, ZERO)
        if recebido or custo:
            linhas.append({
                'projeto': None,
                'recebido': recebido,
                'custo': custo,
                'saldo': recebido - custo,
            })

    return {
        'total_recebido': total_recebido,
        'total_pago': total_pago,
        'saldo': total_recebido - total_pago,
        'por_projeto': linhas,
    }
