from pathlib import Path
import secrets
BASE_DIR=Path(__file__).resolve().parent.parent
SECRET_KEY=secrets.token_hex(32)
DEBUG=False
ALLOWED_HOSTS=['localhost','127.0.0.1']
ROOT_URLCONF='backend.django_urls'
MIDDLEWARE=[]
DATABASES={'default':{'ENGINE':'django.db.backends.sqlite3','NAME':BASE_DIR/'db.sqlite3'}}
INSTALLED_APPS=[]
USE_TZ=True

DATA_UPLOAD_MAX_MEMORY_SIZE=64*1024*1024
