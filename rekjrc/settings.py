from pathlib import Path
import os
import sys
import environ

# ------------------------------
# Base Paths
# ------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent

# ------------------------------
# Initialize environment
# ------------------------------
env = environ.Env()
environ.Env.read_env(os.path.join(BASE_DIR, '.env'))

# ------------------------------
# Security
# ------------------------------
SECRET_KEY = env('SECRET_KEY', default='django-insecure-default')
DEBUG = env.bool('DEBUG', default=False)

ALLOWED_HOSTS = [
    "10.1.1.63",
    "127.0.0.1",
    'localhost',
    'rekjrc.com',
    'www.rekjrc.com',
]

INTERNAL_IPS = [
    "127.0.0.1",
    "10.1.1.63",
]

# ------------------------------
# Stripe (optional)
# ------------------------------
STRIPE_PUBLIC_KEY = env('STRIPE_PUBLIC_KEY', default='')
STRIPE_SECRET_KEY = env('STRIPE_SECRET_KEY', default='')
STRIPE_WEBHOOK_SECRET = env('STRIPE_WEBHOOK_SECRET', default='')

# ------------------------------
# Email (Mailgun SMTP) -- order confirmations, etc.
# ------------------------------
EMAIL_BACKEND = env('EMAIL_BACKEND', default='django.core.mail.backends.smtp.EmailBackend')
EMAIL_HOST = env('EMAIL_HOST', default='smtp.mailgun.org')
EMAIL_PORT = env.int('EMAIL_PORT', default=587)
EMAIL_USE_TLS = env.bool('EMAIL_USE_TLS', default=True)
EMAIL_HOST_USER = env('EMAIL_HOST_USER', default='')
EMAIL_HOST_PASSWORD = env('EMAIL_HOST_PASSWORD', default='')
DEFAULT_FROM_EMAIL = env('DEFAULT_FROM_EMAIL', default=EMAIL_HOST_USER)
# mail.rekjrc.com is send-only (no MX record), so replies to DEFAULT_FROM_EMAIL
# would bounce -- route replies to a real mailbox instead.
REPLY_TO_EMAIL = env('REPLY_TO_EMAIL', default=DEFAULT_FROM_EMAIL)

# ------------------------------
# Cloudflare Turnstile (registration captcha)
# ------------------------------
# Defaults are Cloudflare's published "always passes" test keys, so
# registration keeps working out of the box in dev. Swap in real keys
# from the Cloudflare dashboard (Turnstile) for production in .env.
TURNSTILE_SITE_KEY = env('TURNSTILE_SITE_KEY', default='1x00000000000000000000AA')
TURNSTILE_SECRET_KEY = env('TURNSTILE_SECRET_KEY', default='1x0000000000000000000000000000000AA')

# ------------------------------
# Celery Setup
# ------------------------------
CELERY_BROKER_URL = 'redis://localhost:6379/0'
CELERY_RESULT_BACKEND = 'redis://localhost:6379/0'

# Requires a beat process: `celery -A rekjrc beat`
CELERY_BEAT_SCHEDULE = {
    'dispatch-device-webhooks': {
        'task': 'devices.tasks.dispatch_webhooks',
        'schedule': 10.0,
    },
    'prune-webhook-deliveries': {
        'task': 'devices.tasks.prune_webhook_deliveries',
        'schedule': 86400.0,
    },
    'process-device-payloads': {
        'task': 'races.tasks.process_device_payloads',
        'schedule': 5.0,
    },
}

# Device results (races/device_results.py): turns handheld results that the
# Go ingest service stored in devices_devicepayload into race runs.
#   DEVICE_RESULTS_ENABLED -- master switch (off by default).
#   DEVICE_RESULTS_SINCE   -- ISO datetime, e.g. "2026-11-07T12:00:00-05:00".
#                             Only payloads created at/after this are imported,
#                             so the backlog from before the feature existed is
#                             never pulled into races. Required: nothing is
#                             processed while it's unset.
DEVICE_RESULTS_ENABLED = env.bool('DEVICE_RESULTS_ENABLED', default=False)
DEVICE_RESULTS_SINCE = env('DEVICE_RESULTS_SINCE', default='')

# ------------------------------
# Installed Apps
# ------------------------------
INSTALLED_APPS = [
    # Django defaults
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    # Third-party
    'django_user_agents',
    'django_extensions',
    'phonenumber_field',
    'widget_tweaks',
    # Ownable apps
    "devices",
    "builds",
    "clubs",
    "drivers",
    "events",
    "locations",
    "posts",
    "races",
    "stores",
    "teams",
    "tracks",

    # Store apps
    "products",
    "cart",
    "orders",

    # Event apps
    "crawler",
    "dragrace",
    "dragdouble",
    "judged",
    "longjump",
    "stopwatch",
    "topspeed",
    "laprace",
    "roundrobin",
    "swiss",

    # Site apps
    "accounts",
    "chat_app",
    "crud",
    "sponsors",
    "stripe_app",
    "pages",
    "urls_app",
]

# ------------------------------
# Middleware
# ------------------------------
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_user_agents.middleware.UserAgentMiddleware",
]

# ------------------------------
# CORS
# ------------------------------
INSTALLED_APPS += ["corsheaders"]
MIDDLEWARE = ["corsheaders.middleware.CorsMiddleware"] + MIDDLEWARE
CORS_ALLOW_ALL_ORIGINS = False
CORS_ALLOWED_ORIGINS = [
    "http://localhost:8000",
    "http://localhost:3000",
    "https://rekjrc.com",
    "https://www.rekjrc.com",
    "http://10.1.1.63:8000",
    "http://10.1.1.63:3000",
    "http://10.1.1.63",
]

# ------------------------------
# URL Config
# ------------------------------
ROOT_URLCONF = "rekjrc.urls"

# ------------------------------
# Templates
# ------------------------------
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                #"rekjrc.context.device_type",
                "sponsors.context_processors.sponsors_context",
            ],
        },
    },
]

# ------------------------------
# WSGI
# ------------------------------
WSGI_APPLICATION = "rekjrc.wsgi.application"

# ------------------------------
# Database (Postgres)
# ------------------------------
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': env('DB_NAME'),
        'USER': env('DB_USER'),
        'PASSWORD': env('DB_PASSWORD'),
        'HOST': env('DB_HOST'),
        'PORT': env('DB_PORT'),
        'TEST': {'NAME':env('DB_NAME_TEST')},
    }
}

# ------------------------------
# Password Validation
# ------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Tests only: the default password hasher is deliberately slow, and nearly every
# test creates users. Never applies outside `manage.py test`.
if len(sys.argv) > 1 and sys.argv[1] == 'test':
    PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']

# ------------------------------
# Internationalization
# ------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

# ------------------------------
# Static & Media files
# ------------------------------
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [BASE_DIR / "static"]

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# ------------------------------
# Default Primary Key Type
# ------------------------------
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ------------------------------
# Custom User Model
# ------------------------------
AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = [
    "accounts.backends.EmailBackend",
]

# ------------------------------
# Login/Logout redirect
# ------------------------------
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = '/'
LOGOUT_REDIRECT_URL = '/'

# ------------------------------
# CSRF Trusted Origins (Django 6)
# ------------------------------
CSRF_TRUSTED_ORIGINS = env.list('CSRF_TRUSTED_ORIGINS', default=[
    "https://www.rekjrc.com",
    "https://rekjrc.com",
    "http://10.1.1.63",
    "http://127.0.0.1",
    "http://localhost",
])

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {
        "django": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
        "django.request": {
            "handlers": ["console"],
            "level": "ERROR",
            "propagate": False,
        },
    },
}