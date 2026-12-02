from django.http import HttpResponse


def healthz(request):
    """Verificação de liveness usada pelo Render/Docker.

    Não consulta o banco de propósito: o Neon pode estar suspenso por
    inatividade e o processo continua saudável. A checagem de banco acontece
    nas próprias requisições da aplicação.
    """
    return HttpResponse('ok', content_type='text/plain')
