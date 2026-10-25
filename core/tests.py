from django.test import SimpleTestCase
from .texto import normalizar_texto


class TextoTests(SimpleTestCase):
    def test_normaliza_acentos_e_caixa(self):
        self.assertEqual(normalizar_texto('José'), 'jose')
        self.assertEqual(normalizar_texto('Conceição'), 'conceicao')
        self.assertEqual(normalizar_texto('São'), 'sao')
        self.assertEqual(normalizar_texto(None), '')
