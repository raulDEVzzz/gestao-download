from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('sobre-a-ong/', views.sobre_ong, name='sobre_ong'),
    path('aniversarios/', views.aniversarios, name='aniversarios'),
    path('pacientes/', views.lista_pacientes, name='lista_pacientes'),
    path('pacientes/todos/', views.todos_pacientes, name='todos_pacientes'),
    path('pacientes/<int:pk>/adicionar/', views.adicionar_meu_paciente, name='adicionar_meu_paciente'),
    path('pacientes/solicitacoes-vinculo/', views.solicitacoes_vinculo, name='solicitacoes_vinculo'),
    path('pacientes/solicitacoes-vinculo/<int:pk>/<str:decisao>/', views.decidir_solicitacao_vinculo, name='decidir_solicitacao_vinculo'),
    path('pacientes/novo/', views.criar_paciente, name='criar_paciente'),
    path('pacientes/<int:pk>/foto/', views.foto_paciente, name='foto_paciente'),
    path('pacientes/<int:pk>/', views.detalhe_paciente, name='detalhe_paciente'),
    path('pacientes/<int:pk>/editar/', views.editar_paciente, name='editar_paciente'),
    path('pacientes/<int:pk>/arquivar/', views.arquivar_paciente, name='arquivar_paciente'),
    # Compatibilidade: a antiga URL também arquiva, sem apagar dados.
    path('pacientes/<int:pk>/excluir/', views.arquivar_paciente, name='excluir_paciente'),
    path('pacientes/<int:pk>/reativar/', views.reativar_paciente, name='reativar_paciente'),
    path('pacientes/<int:pk>/lembrete-aniversario/', views.registrar_lembrete, name='registrar_lembrete'),
]
