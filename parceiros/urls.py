from django.urls import path

from . import views

urlpatterns = [
    path('', views.lista_parceiros, name='lista_parceiros'),
    path('novo/', views.criar_parceiro, name='criar_parceiro'),
    path('<int:pk>/', views.detalhe_parceiro, name='detalhe_parceiro'),
    path('<int:pk>/editar/', views.editar_parceiro, name='editar_parceiro'),
    path('<int:pk>/alternar-ativo/', views.alternar_ativo_parceiro, name='alternar_ativo_parceiro'),
]
