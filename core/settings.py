import os
import secrets
import urllib.parse
from pathlib import Path

from django.contrib.messages import constants as message_constants
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

def env_bool(name, default):
    value = os.getenv(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {'1', 'true', 'yes', 'on'}:
        return True
    if normalized in {'0', 'false', 'no', 'off'}:
        return False
    raise ImproperlyConfigured(f'{name} deve ser true/false (ou 1/0).')


DEBUG = env_bool('DEBUG', False)

SECRET_KEY = os.getenv('SECRET_KEY', '').strip()
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = secrets.token_urlsafe(50)
    else:
        raise ImproperlyConfigured('Defina uma SECRET_KEY forte no ambiente antes de iniciar o sistema.')
if not DEBUG and (len(SECRET_KEY) < 50 or SECRET_KEY.startswith('django-insecure-')):
    raise ImproperlyConfigured('Em produção, SECRET_KEY deve ser exclusiva e forte (mínimo de 50 caracteres).')

allowed_hosts_setting = os.getenv('ALLOWED_HOSTS', '').strip()
if allowed_hosts_setting:
    ALLOWED_HOSTS = [host.strip() for host in allowed_hosts_setting.split(',') if host.strip()]
else:
    ALLOWED_HOSTS = []
if not ALLOWED_HOSTS:
    if DEBUG:
        ALLOWED_HOSTS = ['localhost', '127.0.0.1']
    else:
        raise ImproperlyConfigured('Defina ALLOWED_HOSTS explicitamente antes de iniciar em produção.')
if not DEBUG and '*' in ALLOWED_HOSTS:
    raise ImproperlyConfigured('ALLOWED_HOSTS não pode conter * em produção.')

SECURE_SSL_REDIRECT = env_bool('SECURE_SSL_REDIRECT', not DEBUG)
SESSION_COOKIE_SECURE = env_bool('SESSION_COOKIE_SECURE', not DEBUG)
CSRF_COOKIE_SECURE = env_bool('CSRF_COOKIE_SECURE', not DEBUG)
SECURE_HSTS_SECONDS = int(
    os.getenv(
        'SECURE_HSTS_SECONDS',
        '31536000' if (not DEBUG and SECURE_SSL_REDIRECT) else '0',
    )
)
if SECURE_HSTS_SECONDS < 0:
    raise ImproperlyConfigured('SECURE_HSTS_SECONDS não pode ser negativo.')
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool('SECURE_HSTS_INCLUDE_SUBDOMAINS', False)
SECURE_HSTS_PRELOAD = env_bool('SECURE_HSTS_PRELOAD', False)
# Caminhos isentos do redirecionamento HTTPS (ex.: health check interno do
# Render, que chega por HTTP). O Django compara sem a barra inicial.
SECURE_REDIRECT_EXEMPT = [
    item.strip()
    for item in os.getenv('SECURE_REDIRECT_EXEMPT', '').split(',')
    if item.strip()
]
if env_bool('USE_X_FORWARDED_PROTO', False):
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# Origens confiáveis para POST atrás do proxy HTTPS (Caddy/Nginx).
# Ex.: CSRF_TRUSTED_ORIGINS=https://sistema.exemplo.org.br
CSRF_TRUSTED_ORIGINS = [
    item.strip()
    for item in os.getenv('CSRF_TRUSTED_ORIGINS', '').split(',')
    if item.strip()
]
for origem in CSRF_TRUSTED_ORIGINS:
    if not origem.startswith(('https://', 'http://')):
        raise ImproperlyConfigured(
            f'CSRF_TRUSTED_ORIGINS inválido: {origem!r}. Use o formato https://dominio.'
        )

# Render injeta o domínio público nesta variável. Aproveitamos para liberar
# ALLOWED_HOSTS e CSRF sem duplicar configuração no painel.
RENDER_EXTERNAL_HOSTNAME = os.getenv('RENDER_EXTERNAL_HOSTNAME', '').strip()
if RENDER_EXTERNAL_HOSTNAME:
    if RENDER_EXTERNAL_HOSTNAME not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)
    origem_render = f'https://{RENDER_EXTERNAL_HOSTNAME}'
    if origem_render not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(origem_render)

# Garante visibilidade dos diagnósticos de startup também com DEBUG=False,
# quando o handler padrão do Django fica restrito a DEBUG=True.
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'startup': {'format': '[{levelname}] {message}', 'style': '{'},
    },
    'handlers': {
        'startup': {
            'class': 'logging.StreamHandler',
            'formatter': 'startup',
        },
    },
    'loggers': {
        'django.startup': {
            'handlers': ['startup'],
            'level': 'INFO',
            'propagate': False,
        },
    },
}

MESSAGE_TAGS = {
    message_constants.ERROR: 'danger',
}

INSTALLED_APPS = [
    'core.apps.CoreConfig',
    'core.apps.GestaoAdminConfig',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # Apps do projeto
    'usuarios',
    'pacientes',
    'prontuarios',
    'parceiros',
    'financeiro',
    'auditoria',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'usuarios.middleware.UsuarioAtivoMiddleware',
    'usuarios.middleware.SenhaProvisoriaMiddleware',
    'usuarios.middleware.RestricaoAcessoMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'core.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'pacientes.context_processors.totais_menu',
                'prontuarios.context_processors.permissoes_prontuarios',
            ],
        },
    },
]

WSGI_APPLICATION = 'core.wsgi.application'

# Banco de dados: usa PostgreSQL se DATABASE_URL estiver configurado, senão SQLite.
# Em produção (DEBUG=False), exige DATABASE_URL ou ALLOW_SQLITE=True explícito.
DATABASE_URL = os.getenv('DATABASE_URL', '').strip()
ALLOW_SQLITE = env_bool('ALLOW_SQLITE', False)


def parse_database_url(valor):
    """Converte a DATABASE_URL em configuração do Django.

    Usuário, senha e nome do banco são decodificados com ``unquote`` para que
    credenciais com caracteres especiais codificados na URL (``%40`` para ``@``,
    ``%3A`` para ``:``, ``%25`` para ``%``) cheguem corretamente ao driver.
    """
    url = urllib.parse.urlparse(valor)
    usuario = url.username
    senha = url.password
    return {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': urllib.parse.unquote(url.path[1:]),
        'USER': urllib.parse.unquote(usuario) if usuario is not None else None,
        'PASSWORD': urllib.parse.unquote(senha) if senha is not None else None,
        'HOST': url.hostname,
        'PORT': url.port or 5432,
        'OPTIONS': {'sslmode': 'require'},
    }


if DATABASE_URL:
    DATABASES = {'default': parse_database_url(DATABASE_URL)}
elif DEBUG or ALLOW_SQLITE:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }
else:
    raise ImproperlyConfigured(
        'Defina DATABASE_URL em produção ou ALLOW_SQLITE=True para usar SQLite explicitamente.'
    )

# O Postgres do docker-compose roda sem SSL na rede interna. DB_SSLMODE=disable
# permite esse cenário sem editar a URL. Em Neon/Supabase mantenha o padrão
# (require), que é o valor já aplicado por parse_database_url().
DB_SSLMODE = os.getenv('DB_SSLMODE', '').strip()
if DATABASE_URL and DB_SSLMODE:
    DATABASES['default'].setdefault('OPTIONS', {})['sslmode'] = DB_SSLMODE

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'pt-br'
TIME_ZONE = 'America/Sao_Paulo'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

PRIVATE_MEDIA_ROOT = BASE_DIR / 'private_media'
# Limite de pixels da foto original, checado antes de decodificar a imagem.
# Protege contra arquivos pequenos em bytes, mas com dimensões enormes.
try:
    FOTO_MAX_PIXELS = int(os.getenv('FOTO_MAX_PIXELS', str(50 * 1000 * 1000)))
except ValueError as erro:
    raise ImproperlyConfigured('FOTO_MAX_PIXELS deve ser um número inteiro.') from erro
if FOTO_MAX_PIXELS <= 0:
    raise ImproperlyConfigured('FOTO_MAX_PIXELS deve ser positivo.')
ANEXO_MAX_BYTES = 10 * 1024 * 1024
# Limite de pixels de imagens anexadas, checado antes de decodificar o conteúdo.
ANEXO_MAX_PIXELS = 50 * 1000 * 1000
ANEXO_EXTENSOES = {'pdf', 'png', 'jpg', 'jpeg', 'webp', 'docx', 'odt'}
ANEXO_CONTENT_TYPES = {
    'pdf': 'application/pdf',
    'png': 'image/png',
    'jpg': 'image/jpeg',
    'jpeg': 'image/jpeg',
    'webp': 'image/webp',
    'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'odt': 'application/vnd.oasis.opendocument.text',
}

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Autenticação
LOGIN_URL = '/usuarios/login/'
LOGIN_REDIRECT_URL = '/'
LOGOUT_REDIRECT_URL = '/usuarios/login/'

SESSION_COOKIE_AGE = int(os.getenv('SESSION_TIMEOUT_SEGUNDOS', '1800'))
SESSION_SAVE_EVERY_REQUEST = True
SESSION_EXPIRE_AT_BROWSER_CLOSE = True

AUTH_USER_MODEL = 'usuarios.Usuario'

TRUSTED_PROXIES = [item.strip() for item in os.getenv('TRUSTED_PROXIES', '').split(',') if item.strip()]

ACESSO_RESTRITO_ATIVO = env_bool('ACESSO_RESTRITO_ATIVO', False)
VIACEP_ATIVO = env_bool('VIACEP_ATIVO', False)
ACESSO_HORARIO_INICIO = os.getenv('ACESSO_HORARIO_INICIO', '08:00').strip() or '08:00'
ACESSO_HORARIO_FIM = os.getenv('ACESSO_HORARIO_FIM', '18:00').strip() or '18:00'
ACESSO_REDES_PERMITIDAS = [
    item.strip()
    for item in os.getenv(
        'ACESSO_REDES_PERMITIDAS',
        '127.0.0.1/32,::1/128,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16',
    ).split(',')
    if item.strip()
]
LIMITES_BLOQUEIO_USUARIO = [(5, 15 * 60), (10, 60 * 60), (15, 24 * 60 * 60)]
LIMITES_BLOQUEIO_IP = [(20, 15 * 60), (40, 60 * 60)]
# Falhas mais antigas que esta janela deixam de contar para o bloqueio
# progressivo (padrão: 24 horas, o maior degrau de bloqueio por usuário).
JANELA_OBSERVACAO_FALHAS = 24 * 60 * 60

ENTIDADE_NOME = os.getenv('ENTIDADE_NOME', '').strip()
ENTIDADE_CNPJ = os.getenv('ENTIDADE_CNPJ', '').strip()
ENTIDADE_ENDERECO = os.getenv('ENTIDADE_ENDERECO', '').strip()
ENTIDADE_TELEFONE = os.getenv('ENTIDADE_TELEFONE', '').strip()
ENTIDADE_EMAIL = os.getenv('ENTIDADE_EMAIL', '').strip()
ENTIDADE_LOGO = os.getenv('ENTIDADE_LOGO', 'static/img/logo_equipe_relatorio.png').strip()
WHATSAPP_MENSAGEM_ANIVERSARIO = os.getenv('WHATSAPP_MENSAGEM_ANIVERSARIO', '').strip() or (
    'Olá, {nome}! Feliz aniversário! Com carinho, {entidade}.'
)
