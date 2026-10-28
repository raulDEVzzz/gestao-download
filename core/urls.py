from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('pacientes.urls')),
    path('usuarios/', include('usuarios.urls')),
    path('prontuarios/', include('prontuarios.urls')),
    path('parceiros/', include('parceiros.urls')),
    path('financeiro/', include('financeiro.urls')),
    path('auditoria/', include('auditoria.urls')),
]
