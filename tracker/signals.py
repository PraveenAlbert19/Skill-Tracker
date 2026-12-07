from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_user_profile(sender, instance, created, **kwargs):
    """Give every newly-created account a learner profile by default."""
    if created:
        from .models import Profile
        Profile.objects.get_or_create(user=instance, defaults={'role': Profile.ROLE_LEARNER})
