"""Локальный показ проекта с пользовательскими страницами ошибок."""
import os

from django.core.management import execute_from_command_line


if __name__ == '__main__':
    os.environ['DJANGO_SETTINGS_MODULE'] = 'blogicum.settings'
    os.environ['DJANGO_DEBUG'] = '0'
    os.environ['BLOGICUM_LOCAL_DEMO'] = '1'
    execute_from_command_line([
        'manage.py', 'runserver', '127.0.0.1:8000', '--insecure', '--noreload',
    ])
