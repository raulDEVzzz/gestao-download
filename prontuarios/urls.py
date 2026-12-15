from django.urls import path
from . import views
from .views_relatorios import relatorios_prontuarios

urlpatterns = [
    path('relatorios/', relatorios_prontuarios, name='relatorios_prontuarios'),
    path('', views.lista_prontuarios, name='lista_prontuarios'),
    path('paciente/<int:paciente_pk>/novo/', views.criar_prontuario, name='criar_prontuario'),
    path('<int:pk>/', views.detalhe_prontuario, name='detalhe_prontuario'),
    path('<int:pk>/editar/', views.editar_prontuario, name='editar_prontuario'),
    path('<int:pk>/versoes/<int:versao_pk>/restaurar/', views.restaurar_versao, name='restaurar_versao'),
    path('<int:pk>/anexos/enviar/', views.upload_anexo, name='upload_anexo'),
    path('<int:pk>/anexos/<int:anexo_pk>/baixar/', views.baixar_anexo, name='baixar_anexo'),
    path('<int:pk>/anexos/<int:anexo_pk>/remover/', views.remover_anexo, name='remover_anexo'),
]
