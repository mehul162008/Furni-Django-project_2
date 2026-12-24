"""
Django settings for myproject project.
Supports local SQLite development and Render PostgreSQL production deployments.
"""

from pathlib import Path
import os
import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from .env if present (never overrides real env vars)
load_dotenv(BASE_DIR / '.env')


# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.environ.get('DEBUG', 'False').strip().lower() in ('1', 'true', 'yes', 'on')

# SECURITY WARNING: keep the secret key used in production secret!
_raw_secret_key = os.environ.get('SECRET_KEY', '').strip()
_is_placeholder = (
    not _raw_secret_key
    or 'replace-this' in _raw_secret_key.lower()
    or 'changeme' in _raw_secret_key.lower()
    or _raw_secret_key.startswith('django-insecure-')
)
if not DEBUG and _is_placeholder:
    raise ImproperlyConfigured(
        'SECRET_KEY must be set to a strong random value in environment variables when DEBUG=False.'
    )
SECRET_KEY = _raw_secret_key or 'django-insecure-local-dev-only-set-env-secret-key'


# Allowed hosts & CSRF trusted origins (auto-includes Render hostname when deployed)
_allowed_hosts = os.environ.get('ALLOWED_HOSTS', '127.0.0.1,localhost')
ALLOWED_HOSTS = [h.strip() for h in _allowed_hosts.split(',') if h.strip()]

RENDER_EXTERNAL_HOSTNAME = os.environ.get('RENDER_EXTERNAL_HOSTNAME', '').strip()
if RENDER_EXTERNAL_HOSTNAME and RENDER_EXTERNAL_HOSTNAME not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)

_default_csrf_origins = (
    'http://127.0.0.1:8000,http://localhost:8000' if DEBUG else ''
)
_csrf_trusted_origins = os.environ.get('CSRF_TRUSTED_ORIGINS', _default_csrf_origins)
CSRF_TRUSTED_ORIGINS = [
    o.strip() for o in _csrf_trusted_origins.split(',') if o.strip()
]
if RENDER_EXTERNAL_HOSTNAME:
    _render_origin = f'https://{RENDER_EXTERNAL_HOSTNAME}'
    if _render_origin not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(_render_origin)


# Application definition

INSTALLED_APPS = [
    'jazzmin',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'myapp',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'myproject.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'myapp.context_processors.furni_context',
            ],
        },
    },
]

WSGI_APPLICATION = 'myproject.wsgi.application'


# Database
# Uses DATABASE_URL (PostgreSQL) in production; safely falls back to local SQLite in dev.
DATABASE_URL = os.environ.get('DATABASE_URL', '').strip()
if DATABASE_URL:
    _db_ssl = os.environ.get('DB_SSL_REQUIRE', 'True').strip().lower() in (
        '1', 'true', 'yes', 'on'
    )
    DATABASES = {
        'default': dj_database_url.parse(
            DATABASE_URL,
            conn_max_age=600,
            conn_health_checks=True,
            ssl_require=_db_ssl,
        )
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Kolkata'
USE_I18N = True
USE_TZ = True


# Static & Media files (WhiteNoise serves collected static files in production)
STATIC_URL = '/static/'
STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')

MEDIA_ROOT = os.path.join(BASE_DIR, 'media')
MEDIA_URL = '/media/'

# Set SERVE_MEDIA_LOCALLY=False if you migrate media uploads to external object storage.
SERVE_MEDIA_LOCALLY = os.environ.get('SERVE_MEDIA_LOCALLY', 'True').strip().lower() in (
    '1', 'true', 'yes', 'on'
)

STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage',
    },
}


# Session & Security settings
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'
X_FRAME_OPTIONS = 'DENY'
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'

if not DEBUG:
    # Render terminates TLS at its reverse proxy; prevent redirect loops.
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = os.environ.get('SECURE_SSL_REDIRECT', 'True').strip().lower() in (
        '1', 'true', 'yes', 'on'
    )
    # Exempt Render's internal health-check probe so it always gets 200 OK.
    SECURE_REDIRECT_EXEMPT = [r'^healthz/$']
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.environ.get('SECURE_HSTS_SECONDS', '31536000'))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True


# Email configuration (falls back to console backend if credentials are unset)
EMAIL_HOST = os.environ.get('EMAIL_HOST', 'smtp.gmail.com')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', '587'))
EMAIL_USE_TLS = os.environ.get('EMAIL_USE_TLS', 'True').strip().lower() in ('1', 'true', 'yes', 'on')
EMAIL_TIMEOUT = int(os.environ.get('EMAIL_TIMEOUT', '10'))
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '').strip()
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '').strip()
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'Furni <noreply@furni.local>')

if EMAIL_HOST_USER and EMAIL_HOST_PASSWORD:
    EMAIL_BACKEND = os.environ.get(
        'EMAIL_BACKEND', 'django.core.mail.backends.smtp.EmailBackend'
    )
else:
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'


# File upload limit (5 MB)
DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024


# Structured console logging for Render (no request bodies or secrets logged)
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'simple': {
            'format': '[{levelname}] {asctime} {name}: {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'simple',
        },
    },
    'loggers': {
        'django': {
            'handlers': ['console'],
            'level': os.environ.get('DJANGO_LOG_LEVEL', 'WARNING'),
        },
        'django.request': {
            'handlers': ['console'],
            'level': 'ERROR',
            'propagate': False,
        },
    },
}


# Jazzmin Admin Branding
JAZZMIN_SETTINGS = {
    'site_title': 'Furni Admin',
    'site_header': 'Furni Marketplace',
    'site_brand': 'Furni.',
    'welcome_sign': 'Welcome to Furni Administration',
    'copyright': 'Furni Furniture Marketplace',
    'search_model': ['myapp.USER', 'myapp.Product', 'myapp.Order'],
    'topmenu_links': [
        {'name': 'View Storefront', 'url': 'index', 'new_window': True},
        {'name': 'Shop', 'url': 'shop', 'new_window': True},
    ],
    'show_ui_builder': False,
    'order_with_respect_to': [
        'myapp',
        'myapp.Order',
        'myapp.OrderItem',
        'myapp.Payment',
        'myapp.Product',
        'myapp.Review',
        'myapp.USER',
        'myapp.Address',
        'myapp.cart',
        'myapp.Wishlist',
        'myapp.Notification',
    ],
}

JAZZMIN_UI_TWEAKS = {
    'theme': 'flatly',
    'navbar': 'navbar-dark',
    'accent': 'accent-success',
    'sidebar': 'sidebar-dark-success',
    'brand_colour': 'navbar-success',
}
