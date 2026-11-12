from django.contrib.admin.apps import AdminConfig


class GestaoAdminConfig(AdminConfig):
    default_site = 'core.admin_site.GestaoAdminSite'
