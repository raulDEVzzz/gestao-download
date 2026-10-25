from django.urls import path
from . import views

urlpatterns = [
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('acesso-restrito/', views.acesso_restrito, name='acesso_restrito'),
    path('', views.lista_usuarios, name='lista_usuarios'),
    path('novo/', views.criar_usuario, name='criar_usuario'),
    path('senha/', views.alterar_senha, name='alterar_senha'),
    path('<int:pk>/redefinir-senha/', views.redefinir_senha, name='redefinir_senha'),
    path('<int:pk>/editar/', views.editar_usuario, name='editar_usuario'),
    path('perfil/', views.perfil_proprio, name='perfil'),
]
