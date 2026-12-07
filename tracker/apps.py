from django.apps import AppConfig


def _seed_content(sender, using='default', **kwargs):
    from django.db import connections
    from .models import Course
    if Course._meta.db_table not in connections[using].introspection.table_names():
        return  # partial migration: the table does not exist yet
    if not Course.objects.using(using).exists():
        from .content import load_content
        load_content()


class TrackerConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'tracker'

    def ready(self):
        from . import signals  # noqa: F401
        from django.db.models.signals import post_migrate
        post_migrate.connect(_seed_content, sender=self)
