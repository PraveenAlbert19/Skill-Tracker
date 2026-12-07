from getpass import getpass

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from tracker.models import Profile


class Command(BaseCommand):
    help = 'Create a JosTEL Skill Track coordinator account.'

    def add_arguments(self, parser):
        parser.add_argument('username')

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        username = options['username']
        if User.objects.filter(username=username).exists():
            raise CommandError(f'User "{username}" already exists.')
        password = getpass('Password: ')
        confirmation = getpass('Confirm password: ')
        if not password or password != confirmation:
            raise CommandError('Passwords were empty or did not match.')
        user = User(username=username, is_staff=False, is_superuser=False)
        user.set_password(password)
        user.save()
        Profile.objects.update_or_create(user=user, defaults={'role': Profile.ROLE_COORDINATOR})
        self.stdout.write(self.style.SUCCESS(f'Coordinator "{username}" created.'))
