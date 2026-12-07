from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied


def user_role(user):
    if not user.is_authenticated:
        return None
    try:
        return user.profile.role
    except Exception:
        # A missing profile is treated as a learner, never as a coordinator.
        return 'learner'


def coordinator_required(view_func):
    """Require an authenticated coordinator; learners receive a styled 403."""
    @wraps(view_func)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path(), login_url='/coordinator/login/')
        if user_role(request.user) != 'coordinator':
            raise PermissionDenied
        return view_func(request, *args, **kwargs)
    return wrapped


def coordinator_login_redirect(request):
    """Send authenticated users to the landing page for their role."""
    return redirect('/coordinator/') if user_role(request.user) == 'coordinator' else redirect('dashboard')
