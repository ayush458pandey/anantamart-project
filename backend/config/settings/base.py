import os
from pathlib import Path
from datetime import timedelta
import dj_database_url
import cloudinary
import cloudinary.uploader
import cloudinary.api

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# --- SECURITY ---
SECRET_KEY = os.environ.get('SECRET_KEY', 'django-insecure-your-secret-key-change-this-in-production')
DEBUG = os.environ.get('DEBUG', 'True') == 'True'

# --- ALLOWED HOSTS ---
ALLOWED_HOSTS = [
    'anantamart-project.onrender.com',
    'api.ananta-mart.in',
    'ananta-mart.in',
    'localhost',
    '127.0.0.1'
]

RENDER_EXTERNAL_HOSTNAME = os.environ.get('RENDER_EXTERNAL_HOSTNAME')
if RENDER_EXTERNAL_HOSTNAME:
    ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)

# --- APPLICATION DEFINITION ---
INSTALLED_APPS = [
    'cloudinary_storage',          # MUST be above django.contrib.staticfiles
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.sitemaps',     # provides the sitemap.xml template
    'cloudinary',                  # Cloudinary support
    
    # Third-party apps
    'rest_framework',
    'django_filters',
    'corsheaders',
    'smart_selects' ,
    'django_celery_beat',
    
    # Local apps
    'apps.products',
    'apps.cart',
    'apps.orders',
    'apps.users.apps.UsersConfig',
    'apps.ai_access.apps.AiAccessConfig',
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware', # MUST be at the top
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware', # Serves static files
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'core.middleware.NoCacheAPIMiddleware',
    'core.middleware.SecurityHeadersMiddleware',
]

ROOT_URLCONF = 'config.urls'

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
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# --- DATABASE (Aiven PostgreSQL) ---
# --- DATABASE CONFIGURATION ---
if os.environ.get('RENDER'):
    # PRODUCTION: Use the PostgreSQL URL from Render with SSL
    DATABASES = {
        'default': dj_database_url.config(
            default=os.environ.get('DATABASE_URL'),
            conn_max_age=600,
            ssl_require=True
        )
    }
else:
    # LOCAL: Use strictly SQLite without any SSL options
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

# --- STATIC & MEDIA STORAGE ---
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [BASE_DIR / 'static']

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Cloudinary Credentials (Set in Render Environment Variables)
CLOUDINARY_STORAGE = {
    'CLOUD_NAME': os.environ.get('CLOUDINARY_CLOUD_NAME'),
    'API_KEY': os.environ.get('CLOUDINARY_API_KEY'),
    'API_SECRET': os.environ.get('CLOUDINARY_API_SECRET'),
}

# Settings to prevent WhiteNoise crashes
WHITENOISE_MANIFEST_STRICT = False 
WHITENOISE_USE_FINDERS = True 

if not DEBUG:
    # --- PRODUCTION SETTINGS ---
    STATICFILES_STORAGE = 'django.contrib.staticfiles.storage.StaticFilesStorage'
    DEFAULT_FILE_STORAGE = 'cloudinary_storage.storage.MediaCloudinaryStorage'
    
    # Django 5/6 Standard
    STORAGES = {
        "default": {
            "BACKEND": "cloudinary_storage.storage.MediaCloudinaryStorage",
        },
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
        },
    }
else:
    # --- LOCAL DEVELOPMENT SETTINGS ---
    STATICFILES_STORAGE = 'django.contrib.staticfiles.storage.StaticFilesStorage'
    DEFAULT_FILE_STORAGE = 'django.core.files.storage.FileSystemStorage'
    
    STORAGES = {
        "default": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
        },
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
        },
    }

# --- REMAINING SETTINGS ---
TIME_ZONE = 'Asia/Kolkata'
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# --- JWT ---
# The access token is short-lived and held in memory by the client. The refresh
# token is delivered in an HttpOnly cookie so page scripts cannot read it.
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=15),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
    'ROTATE_REFRESH_TOKENS': False,
    'BLACKLIST_AFTER_ROTATION': False,
    'UPDATE_LAST_LOGIN': True,
}

# Cookie that carries the refresh token. `samesite=None` is required because
# the Vercel frontend and the Render API are different sites; browsers reject
# `SameSite=None` without `Secure`, so both flip together.
REFRESH_TOKEN_COOKIE = {
    'key': 'refresh_token',
    'path': '/api/',
    'samesite': 'Lax' if DEBUG else 'None',
    'secure': not DEBUG,
}

# --- PASSWORD POLICY ---
# Enforced by django.contrib.auth.password_validation.validate_password(),
# which RegisterSerializer and PasswordResetConfirmView call explicitly.
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
        'OPTIONS': {'max_similarity': 0.7},
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {'min_length': 10},
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# Update REST_FRAMEWORK to use JWT authentication
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': ['rest_framework.permissions.IsAuthenticated'],
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 100,
    # Per-token limit for the restricted AI API. Keyed on the token prefix,
    # not the client IP, because an AI provider may call from many addresses.
    # `login` / `register` are used by ScopedRateThrottle on the auth views;
    # they must exist here too, because production.py is not the only settings
    # module the API can boot with.
    'DEFAULT_THROTTLE_RATES': {
        'ai_token': '60/minute',
        'login': '5/minute',
        'register': '3/minute',
    },
}

# --- UPLOAD LIMITS ---
# AI image uploads are capped at 200 KB after processing, but the raw upload
# can be larger (a 4 MB JPEG that compresses well). These limits keep an
# oversized body from being buffered in memory before validation runs.
DATA_UPLOAD_MAX_MEMORY_SIZE = 8 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 8 * 1024 * 1024

# --- AI DRAFT PUBLISHING RULES ---
# Whether an AI draft must have at least one image before it can be approved.
# Disabled so bulk imports can be approved first and have images added later;
# the storefront falls back to a placeholder for products without one.
AI_DRAFT_REQUIRE_IMAGE = False

# --- CORS & CSRF PRODUCTION CONFIG ---
CORS_ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "https://anantamart-project.onrender.com",
    "https://ananta-mart.in",
    "https://www.ananta-mart.in",
    "https://anantamart-project.vercel.app",
]
CORS_ALLOW_CREDENTIALS = True

CSRF_TRUSTED_ORIGINS = [
    "https://anantamart-project.onrender.com",
    "https://api.ananta-mart.in",
    "https://ananta-mart.in",
    "https://www.ananta-mart.in",
    "https://anantamart-project.vercel.app",
]

# Guest Cart & Session Security Settings
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SESSION_COOKIE_SAMESITE = 'None'
    CSRF_COOKIE_SAMESITE = 'None'

# --- RAZORPAY PAYMENT GATEWAY CONFIGURATION ---
RAZORPAY_KEY_ID = os.environ.get('RAZORPAY_KEY_ID', '')
RAZORPAY_KEY_SECRET = os.environ.get('RAZORPAY_KEY_SECRET', '')

# --- GOOGLE SIGN-IN ---
GOOGLE_CLIENT_ID = os.environ.get('GOOGLE_CLIENT_ID', '646623686463-crek4p60hrug0s098qv50i45u6edcpet.apps.googleusercontent.com')

# --- Smart Selects Configuration ---
USE_DJANGO_JQUERY = True
JQUERY_URL = False
SMART_SELECTS_USE_BOOTSTRAP = False

# --- LOGGING CONFIGURATION ---
# This ensures errors are logged to the console (visible in Render logs)
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'level': 'DEBUG',
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'INFO',
    },
    'loggers': {
        'django': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
        'django.request': {
            'handlers': ['console'],
            'level': 'ERROR',
            'propagate': False,
        },
    },
}

# --- EMAIL CONFIGURATION (SMTP) ---
EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_HOST = 'smtp.gmail.com'
EMAIL_PORT = 587  # TLS port
EMAIL_USE_TLS = True
EMAIL_USE_SSL = False
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD')
DEFAULT_FROM_EMAIL = EMAIL_HOST_USER
SERVER_EMAIL = EMAIL_HOST_USER

# --- CACHING (Redis or Local Memory) ---
REDIS_URL = os.environ.get('REDIS_URL')
if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django_redis.cache.RedisCache",
            "LOCATION": REDIS_URL,
            "OPTIONS": {
                "CLIENT_CLASS": "django_redis.client.DefaultClient",
            }
        }
    }
else:
    # Fallback to local memory caching if no Redis URL is provided
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'anantamart-cache',
        }
    }

# List of admin emails to receive order notifications
ADMIN_EMAILS = [os.environ.get('ADMIN_EMAIL', 'ayush458pandey@gmail.com')]

# --- CELERY CONFIGURATION ---
CELERY_BROKER_URL = REDIS_URL or 'memory://'
CELERY_RESULT_BACKEND = REDIS_URL or 'cache+memory://'
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 30 * 60  # 30 minutes hard limit
CELERY_TASK_SOFT_TIME_LIMIT = 25 * 60  # 25 minutes soft limit
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_TASK_ALWAYS_EAGER = os.environ.get('CELERY_TASK_ALWAYS_EAGER', 'False') == 'True'
