from pacientes.permissoes import pode_escrever_prontuarios, pode_ler_prontuarios


def permissoes_prontuarios(request):
    return {
        'pode_ler_prontuarios': pode_ler_prontuarios(request.user),
        'pode_escrever_prontuarios': pode_escrever_prontuarios(request.user),
    }
