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


def registrar_versao(*, prontuario, usuario, acao, motivo='', dados_anteriores=None):
    return VersaoProntuario.objects.create(
        prontuario=prontuario,
        acao=acao,
        alterado_por=usuario,
        motivo=motivo,
        dados_anteriores=dados_anteriores or {},
        dados_novos=retrato(prontuario),
    )
