from django.urls import path

from . import views

urlpatterns = [
    path('', views.dashboard_financeiro, name='dashboard_financeiro'),
    path('projetos/', views.lista_projetos, name='lista_projetos'),
    path('projetos/novo/', views.criar_projeto, name='criar_projeto'),
    path('projetos/<int:pk>/', views.detalhe_projeto, name='detalhe_projeto'),
    path('projetos/<int:pk>/editar/', views.editar_projeto, name='editar_projeto'),
    path('projetos/<int:pk>/alternar-ativo/', views.alternar_ativo_projeto, name='alternar_ativo_projeto'),
    path('contribuicoes/', views.lista_contribuicoes, name='lista_contribuicoes'),
    path('contribuicoes/nova/', views.criar_contribuicao, name='criar_contribuicao'),
    path('contribuicoes/<int:pk>/', views.detalhe_contribuicao, name='detalhe_contribuicao'),
    path('contribuicoes/<int:pk>/editar/', views.editar_contribuicao, name='editar_contribuicao'),
    path('contribuicoes/<int:pk>/cancelar/', views.cancelar_contribuicao, name='cancelar_contribuicao'),
    path('despesas/', views.lista_despesas, name='lista_despesas'),
    path('despesas/nova/', views.criar_despesa, name='criar_despesa'),
    path('despesas/<int:pk>/', views.detalhe_despesa, name='detalhe_despesa'),
    path('despesas/<int:pk>/editar/', views.editar_despesa, name='editar_despesa'),
    path('despesas/<int:pk>/cancelar/', views.cancelar_despesa, name='cancelar_despesa'),
]
