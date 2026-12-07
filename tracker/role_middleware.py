from django.shortcuts import redirect


class CoordinatorLearnerPageGuard:
    """Keep coordinator accounts inside their read-only coordinator area."""
    EXEMPT_PREFIXES = ('/coordinator/', '/admin/', '/logout/')

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if user.is_authenticated and not request.path.startswith(self.EXEMPT_PREFIXES):
            try:
                is_coordinator = user.profile.role == 'coordinator'
            except Exception:
                is_coordinator = False
            if is_coordinator:
                return redirect('/coordinator/')
        return self.get_response(request)
