from django.test import TestCase, override_settings


class HealthzTests(TestCase):
    def test_healthz_responde_sem_login(self):
        resposta = self.client.get('/healthz/')
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.content, b'ok')

    @override_settings(
        SECURE_SSL_REDIRECT=True,
        SECURE_REDIRECT_EXEMPT=[r'^healthz/$'],
    )
    def test_healthz_nao_redireciona_para_https(self):
        resposta = self.client.get('/healthz/')
        self.assertEqual(resposta.status_code, 200)

    @override_settings(
        SECURE_SSL_REDIRECT=True,
        SECURE_REDIRECT_EXEMPT=[r'^healthz/$'],
    )
    def test_demais_rotas_redirecionam_para_https(self):
        resposta = self.client.get('/usuarios/login/')
        self.assertEqual(resposta.status_code, 301)
        self.assertTrue(resposta['Location'].startswith('https://'))
