from django.core.management.base import BaseCommand

from tracker.content import load_content


class Command(BaseCommand):
    help = 'Create or refresh the built-in courses, roadmaps and practical labs.'

    def handle(self, *args, **opts):
        load_content()
        self.stdout.write(self.style.SUCCESS('Courses, roadmaps and labs are up to date.'))
