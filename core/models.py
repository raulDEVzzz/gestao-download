from django.db import models


class RegistroImutavelQuerySet(models.QuerySet):
    """QuerySet para registros históricos que não podem ser reescritos.

    ``update()``, ``bulk_update()`` e ``delete()`` em massa contornariam a
    imutabilidade garantida pelos métodos de instância. Operações de criação
    (``create()``, ``bulk_create()``) e consultas continuam disponíveis.
    """

    def update(self, **kwargs):
        raise ValueError(
            f'{self.model._meta.verbose_name_plural} são imutáveis e não podem '
            'ser alterados em massa.'
        )

    def bulk_update(self, objs, fields, batch_size=None):
        raise ValueError(
            f'{self.model._meta.verbose_name_plural} são imutáveis e não podem '
            'ser alterados em massa.'
        )

    def delete(self):
        raise ValueError(
            f'{self.model._meta.verbose_name_plural} são imutáveis e não podem '
            'ser excluídos em massa.'
        )


class RegistroImutavelManager(models.Manager.from_queryset(RegistroImutavelQuerySet)):
    """Manager padrão dos modelos cuja trilha histórica é imutável."""
