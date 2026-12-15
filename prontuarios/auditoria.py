from datetime import date, time

from django.utils import timezone

from .models import VersaoProntuario


def _valor(value):
    """Converte valores de data/hora para uma representação estável em JSON."""
    return value.isoformat() if value is not None and hasattr(value, 'isoformat') else value


def retrato(prontuario):
    """Retorna os campos clínicos e de autoria que devem compor a versão."""
    return {
        'Paciente (ID)': prontuario.paciente_id,
        'Profissional responsável (ID)': prontuario.profissional_id,
        'Tipo de consulta': prontuario.get_tipo_consulta_display(),
        'Data da consulta': _valor(prontuario.data_consulta),
        'Hora da consulta': _valor(prontuario.hora_consulta),
        'Queixa principal': prontuario.queixa_principal,
        'Evolução geral': prontuario.evolucao,
        'Evolução física': prontuario.evolucao_fisica,
        'Evolução cognitiva': prontuario.evolucao_cognitiva,
        'Evolução comportamental': prontuario.evolucao_comportamental,
        'Conduta': prontuario.conduta,
        'Próxima consulta': _valor(prontuario.proxima_consulta),
        'Observações': prontuario.observacoes,
        'Anexos': [
            {
                'id': anexo.pk,
                'nome': anexo.nome_original,
                'tamanho': anexo.tamanho,
                'enviado_por': anexo.enviado_por_id,
                'criado_em': _valor(anexo.criado_em),
            }
            for anexo in prontuario.anexos.filter(ativo=True).order_by('pk')
        ],
    }


_CAMPOS_TEXTO_RETRATO = {
    'Queixa principal': 'queixa_principal',
    'Evolução geral': 'evolucao',
    'Evolução física': 'evolucao_fisica',
    'Evolução cognitiva': 'evolucao_cognitiva',
    'Evolução comportamental': 'evolucao_comportamental',
    'Conduta': 'conduta',
    'Observações': 'observacoes',
}


def _data_retrato(valor):
    if isinstance(valor, str):
        return date.fromisoformat(valor) if valor else None
    return valor if isinstance(valor, date) else None


def _hora_retrato(valor):
    if isinstance(valor, str):
        return time.fromisoformat(valor) if valor else None
    return valor if isinstance(valor, time) else None


def aplicar_retrato(prontuario, dados, usuario):
    """Volta o prontuário ao estado guardado em ``dados`` (retrato de uma versão).

    Restaura os campos clínicos e a situação (ativo/removido) dos anexos.
    Paciente e profissional responsável nunca são alterados — o registro
    continua sendo do mesmo atendimento. Chaves ausentes no retrato
    (versões antigas) são ignoradas.
    """
    dados = dados or {}

    tipos_por_rotulo = {
        rotulo: codigo for codigo, rotulo in prontuario.TIPO_CONSULTA_CHOICES
    }
    if 'Tipo de consulta' in dados:
        codigo = tipos_por_rotulo.get(dados['Tipo de consulta'])
        if codigo:
            prontuario.tipo_consulta = codigo
    if 'Data da consulta' in dados:
        prontuario.data_consulta = _data_retrato(dados['Data da consulta'])
    if 'Hora da consulta' in dados:
        prontuario.hora_consulta = _hora_retrato(dados['Hora da consulta'])
    if 'Próxima consulta' in dados:
        prontuario.proxima_consulta = _data_retrato(dados['Próxima consulta'])
    for rotulo, campo in _CAMPOS_TEXTO_RETRATO.items():
        if rotulo in dados:
            setattr(prontuario, campo, dados[rotulo] or '')
    prontuario.save()

    if isinstance(dados.get('Anexos'), list):
        alvo_ids = {
            item.get('id') for item in dados['Anexos'] if isinstance(item, dict)
        }
        agora = timezone.now()
        for anexo in prontuario.anexos.all():
            if anexo.pk in alvo_ids and not anexo.ativo:
                anexo.ativo = True
                anexo.removido_em = None
                anexo.removido_por = None
                anexo.save(update_fields=['ativo', 'removido_em', 'removido_por'])
            elif anexo.pk not in alvo_ids and anexo.ativo:
                anexo.ativo = False
                anexo.removido_em = agora
                anexo.removido_por = usuario
                anexo.save(update_fields=['ativo', 'removido_em', 'removido_por'])


def registrar_versao(*, prontuario, usuario, acao, motivo='', dados_anteriores=None):
    return VersaoProntuario.objects.create(
        prontuario=prontuario,
        acao=acao,
        alterado_por=usuario,
        motivo=motivo,
        dados_anteriores=dados_anteriores or {},
        dados_novos=retrato(prontuario),
    )
