from getpass import getpass

from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Create a JosTEL Skill Track login ID. Usage: python manage.py create_login <username> [--email you@x.com] [--password ...]'

    def add_arguments(self, parser):
        parser.add_argument('username')
        parser.add_argument('--email', default='')
        parser.add_argument('--password', help='Omit to be prompted securely.')

    def handle(self, *args, **o):
        username = o['username'].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise CommandError(f'Login ID "{username}" already exists.')
        password = o['password'] or getpass('Password: ')
        try:
            validate_password(password)
        except ValidationError as e:
            raise CommandError(' '.join(e.messages))
        User.objects.create_user(username, o['email'], password)
        self.stdout.write(self.style.SUCCESS(f'Login ID created: {username}. Sign in at /login/'))
