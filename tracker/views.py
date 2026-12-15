import secrets
import logging
import json
import urllib.error
import urllib.request
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login
from django.contrib.auth.hashers import check_password, make_password
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.urls import reverse_lazy
from django.utils import timezone
from django.core.exceptions import ValidationError
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from .forms import GoalForm, RegisterForm, SkillForm, TaskForm
from .models import (Activity, Course, Enrollment, Goal, Lab, LabProgress, Module, ModuleProgress, Skill, Task, LearningSession, CoordinatorQuestion, CoordinatorAssignment, DailyTaskUpdate, Profile)
from .pdf import render_pdf
from .permissions import coordinator_login_redirect, user_role


logger = logging.getLogger(__name__)


def log(user, message):
    Activity.objects.create(user=user, message=message)


def sync_course_skills(user, course=None, demote=False):
    """Synchronize course-linked skill status with actual course completion."""
    skills = Skill.objects.filter(user=user, course__isnull=False).select_related('course')
    if course is not None:
        skills = skills.filter(course=course)
    for skill in skills:
        progress_value = skill.course.progress_for(user)
        if progress_value >= 100 and skill.status != 'completed':
            skill.status = 'completed'
            skill.save(update_fields=['status'])
            log(user, f'Completed skill: {skill.name}')
        elif demote and progress_value < 100 and skill.status == 'completed':
            skill.status = 'in_progress'
            skill.save(update_fields=['status'])



def login_view(request):
    """Authenticate the selected account type through the shared login page."""
    if request.user.is_authenticated:
        return coordinator_login_redirect(request)

    account_type = request.POST.get('account_type', request.GET.get('role', 'learner'))
    if account_type not in ('learner', 'coordinator'):
        account_type = 'learner'

    form = AuthenticationForm(request, data=request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.get_user()
        if user_role(user) != account_type:
            # Keep the message generic so the page does not disclose account roles.
            form.add_error(None, 'Username or password is incorrect. Try again.')
        else:
            login(request, user)
            if account_type == 'coordinator':
                return redirect('/coordinator/')
            next_url = request.POST.get('next') or request.GET.get('next')
            if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
                return redirect(next_url)
            return redirect('dashboard')

    return render(request, 'registration/login.html', {
        'form': form,
        'next': request.POST.get('next') or request.GET.get('next', ''),
        'account_type': account_type,
    })


COORDINATOR_OTP_SESSION_KEY = 'pending_coordinator_signup'
COORDINATOR_OTP_SECONDS = 5 * 60
COORDINATOR_OTP_RESEND_SECONDS = 60
COORDINATOR_OTP_MAX_ATTEMPTS = 5


def _send_coordinator_otp(request, pending):
    """Send coordinator OTP through Resend's HTTPS API (works on Render Free)."""
    api_key = getattr(settings, 'RESEND_API_KEY', '')
    from_email = getattr(settings, 'RESEND_FROM_EMAIL', 'onboarding@resend.dev')
    if not api_key:
        return False, 'Email delivery is not configured. Add RESEND_API_KEY in Render.'

    code = f'{secrets.randbelow(1_000_000):06d}'
    pending.update({
        'otp_hash': make_password(code),
        'expires_at': (timezone.now() + timedelta(seconds=COORDINATOR_OTP_SECONDS)).timestamp(),
        'last_sent_at': timezone.now().timestamp(),
        'attempts': 0,
    })
    pending['email_sent'] = False
    payload = {
        'from': from_email,
        'to': [pending['email']],
        'subject': 'Your SkillTrack coordinator verification code',
        'text': (
            f'Hello {pending["username"]},\n\n'
            f'Your SkillTrack coordinator verification code is {code}.\n'
            'This code expires in 5 minutes and can be used only once. If you did not request this, ignore this email.'
        ),
    }
    req = urllib.request.Request(
        'https://api.resend.com/emails',
        data=json.dumps(payload).encode('utf-8'),
        headers={'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'},
        method='POST',
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            if response.status not in (200, 201, 202):
                raise RuntimeError(f'Resend returned HTTP {response.status}')
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode('utf-8', errors='replace')[:1000]
        logger.error('Coordinator OTP email API rejected request: HTTP %s: %s', exc.code, detail)
        request.session.pop(COORDINATOR_OTP_SESSION_KEY, None)
        return False, 'The email service rejected the request. Check the Resend API key and sender verification in Render.'
    except (urllib.error.URLError, TimeoutError, OSError, RuntimeError):
        logger.exception('Coordinator OTP email API request failed for %s', pending.get('email', '<unknown>'))
        request.session.pop(COORDINATOR_OTP_SESSION_KEY, None)
        return False, 'The email service could not be reached. Please try again later.'

    pending['email_sent'] = True
    request.session[COORDINATOR_OTP_SESSION_KEY] = pending
    request.session.modified = True
    return True, 'A six-digit verification code has been sent to your email address.'

def register(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'GET' and request.GET.get('restart') == '1':
        request.session.pop(COORDINATOR_OTP_SESSION_KEY, None)
        messages.info(request, 'Start a new registration below.')

    pending = request.session.get(COORDINATOR_OTP_SESSION_KEY)

    # Verification and resend are separate from the account-details form.
    if request.method == 'POST' and request.POST.get('action') == 'verify_code':
        if not pending:
            messages.error(request, 'Your verification session has expired. Please register again.')
            return redirect('register')
        if not pending.get('email_sent'):
            messages.error(request, 'The verification email has not been sent yet. Use Resend verification code first.')
            return render(request, 'registration/register.html', {
                'form': RegisterForm(), 'otp_pending': True, 'otp_sent': False,
                'otp_email': pending.get('email', ''),
            })

        if timezone.now().timestamp() > pending.get('expires_at', 0):
            request.session.pop(COORDINATOR_OTP_SESSION_KEY, None)
            messages.error(request, 'That verification code has expired. Please register again.')
            return redirect('register')

        if pending.get('attempts', 0) >= COORDINATOR_OTP_MAX_ATTEMPTS:
            request.session.pop(COORDINATOR_OTP_SESSION_KEY, None)
            messages.error(request, 'Too many incorrect attempts. Please register again.')
            return redirect('register')

        supplied_code = request.POST.get('verification_code', '').strip()
        if not (supplied_code.isdigit() and len(supplied_code) == 6 and
                check_password(supplied_code, pending.get('otp_hash', ''))):
            pending['attempts'] = pending.get('attempts', 0) + 1
            request.session[COORDINATOR_OTP_SESSION_KEY] = pending
            messages.error(request, 'The verification code is incorrect.')
            return render(request, 'registration/register.html', {
                'form': RegisterForm(), 'otp_pending': True, 'otp_sent': True, 'otp_email': pending.get('email', ''),
            })

        User = get_user_model()
        try:
            with transaction.atomic():
                if User.objects.filter(username__iexact=pending['username']).exists():
                    raise IntegrityError('Username is already registered.')
                user = User.objects.create(
                    username=pending['username'],
                    email=pending['email'],
                    password=pending['password'],
                )
                profile, _ = Profile.objects.get_or_create(user=user)
                profile.role = Profile.ROLE_COORDINATOR
                profile.save(update_fields=['role'])
        except IntegrityError:
            request.session.pop(COORDINATOR_OTP_SESSION_KEY, None)
            messages.error(request, 'That username is already registered. Please choose a different username.')
            return redirect('register')

        request.session.pop(COORDINATOR_OTP_SESSION_KEY, None)
        # The account is created only after OTP verification, so authenticate it
        # through Django's configured backend before establishing the session.
        user.backend = 'django.contrib.auth.backends.ModelBackend'
        login(request, user)
        log(user, 'Joined JosTEL Skill Track as coordinator')
        messages.success(request, 'Your email is verified and your coordinator account is ready.')
        return redirect('/coordinator/')

    if request.method == 'POST' and request.POST.get('action') == 'resend_code':
        if not pending:
            messages.error(request, 'Your verification session has expired. Please register again.')
            return redirect('register')
        remaining = COORDINATOR_OTP_RESEND_SECONDS - (
            timezone.now().timestamp() - pending.get('last_sent_at', 0)
        )
        if remaining > 0:
            messages.warning(request, f'Please wait {int(remaining) + 1} seconds before requesting another code.')
        else:
            sent, notice = _send_coordinator_otp(request, pending)
            (messages.success if sent else messages.error)(request, notice)
        pending = request.session.get(COORDINATOR_OTP_SESSION_KEY)
        return render(request, 'registration/register.html', {
            'form': RegisterForm(), 'otp_pending': bool(pending), 'otp_sent': bool(pending and pending.get('email_sent')), 'otp_email': pending.get('email', '') if pending else '',
        })

    form = RegisterForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        if form.cleaned_data['account_type'] == Profile.ROLE_COORDINATOR:
            user = form.save(commit=False)
            pending = {
                'username': user.username,
                'email': form.cleaned_data['email'],
                # UserCreationForm has already applied Django's password hash.
                'password': user.password,
            }
            sent, notice = _send_coordinator_otp(request, pending)
            (messages.success if sent else messages.error)(request, notice)
            if sent:
                return render(request, 'registration/register.html', {
                    'form': RegisterForm(), 'otp_pending': True, 'otp_sent': True, 'otp_email': pending['email'],
                })
        else:
            user = form.save()
            login(request, user)
            log(user, 'Joined JosTEL Skill Track')
            messages.success(request, 'Welcome to JosTEL Skill Track. Add your first skill to get started.')
            return redirect('dashboard')

    return render(request, 'registration/register.html', {
        'form': form,
        'otp_pending': bool(pending),
        'otp_sent': bool(pending and pending.get('email_sent')),
        'otp_email': pending.get('email', '') if pending else '',
    })


@login_required
def dashboard(request):
    user, today = request.user, timezone.localdate()
    sync_course_skills(user)
    skills = list(Skill.objects.filter(user=user).prefetch_related('goals', 'tasks'))
    total = len(skills)
    counts = {key: sum(s.status == key for s in skills) for key, _ in Skill.STATUSES}
    overall = round(sum(s.progress for s in skills) / total) if total else 0

    top = sorted(skills, key=lambda s: -s.progress)[:8]
    tasks = Task.objects.filter(user=user)
    goals = Goal.objects.filter(user=user)
    charts = {'skills': {'labels': [s.name for s in top], 'values': [s.progress for s in top]}}
    my_courses = [{'course': e.course, 'progress': e.course.progress_for(user)}
                  for e in Enrollment.objects.filter(user=user).select_related('course')[:3]]
    coordinator_names = list(request.user.coordinator_assignments.select_related('coordinator').values_list('coordinator__username', flat=True))
    return render(request, 'tracker/dashboard.html', {
        'coordinator_names': coordinator_names,
        'my_courses': my_courses,
        'total': total, 'counts': counts, 'overall': overall, 'charts': charts,
        'recent': Activity.objects.filter(user=user)[:8],
        'upcoming': tasks.filter(completed=False)[:5],
        'pending_tasks': tasks.filter(completed=False).count(),
        'active_goals': goals.filter(progress__lt=100).count(),
        'done_goals': goals.filter(progress__gte=100).count(),
    })


@login_required
def progress(request):
    user = request.user
    sync_course_skills(user)
    skills = list(Skill.objects.filter(user=user).prefetch_related('goals', 'tasks'))
    by_cat = {}
    for s in skills:
        by_cat.setdefault(s.get_category_display(), []).append(s.progress)
    charts = {'category': {'labels': list(by_cat), 'values': [round(sum(v) / len(v)) for v in by_cat.values()]}}
    return render(request, 'tracker/progress.html', {
        'skills': sorted(skills, key=lambda s: -s.progress), 'charts': charts,
        'goals': Goal.objects.filter(user=user).select_related('skill'),
        'history': Activity.objects.filter(user=user)[:50],
    })


# ---- CRUD (every query is scoped to request.user) ----
class Owned(LoginRequiredMixin):
    label = ''

    def get_queryset(self):
        return self.model.objects.filter(user=self.request.user)


class SaveView(Owned):
    template_name = 'tracker/form.html'
    verb = ''

    def get_form_kwargs(self):
        kw = super().get_form_kwargs()
        kw['user'] = self.request.user
        return kw

    def form_valid(self, form):
        form.instance.user = self.request.user
        response = super().form_valid(form)
        log(self.request.user, f'{self.verb} {self.label}: {self.object}')
        messages.success(self.request, f'{self.label.capitalize()} saved.')
        return response

    def get_context_data(self, **kw):
        ctx = super().get_context_data(**kw)
        ctx['form_title'] = f"{'Edit' if getattr(self, 'object', None) else 'Add'} {self.label}"
        ctx['cancel_url'] = self.success_url
        return ctx


class RemoveView(Owned, DeleteView):
    template_name = 'tracker/confirm_delete.html'

    def form_valid(self, form):
        name = str(self.object)
        response = super().form_valid(form)
        log(self.request.user, f'Deleted {self.label}: {name}')
        messages.success(self.request, f'{self.label.capitalize()} deleted.')
        return response

    def get_context_data(self, **kw):
        ctx = super().get_context_data(**kw)
        ctx.update(label=self.label, cancel_url=self.success_url)
        return ctx


def match_course(name, courses):
    """Course a skill opens when not linked explicitly: same title, or a unique title that starts
    with the skill name (so 'Python' opens 'Python Programming')."""
    n = name.strip().lower()
    for c in courses:
        if c.title.lower() == n:
            return c
    starts = [c for c in courses if len(n) >= 3 and c.title.lower().startswith(n)]
    return starts[0] if len(starts) == 1 else None


class SkillList(Owned, ListView):
    model, template_name, context_object_name = Skill, 'tracker/skill_list.html', 'skills'

    def get_queryset(self):
        sync_course_skills(self.request.user)
        qs = super().get_queryset().select_related('course').prefetch_related('goals', 'tasks')
        status = self.request.GET.get('status')
        return qs.filter(status=status) if status in dict(Skill.STATUSES) else qs

    def get_context_data(self, **kw):
        ctx = super().get_context_data(**kw)
        courses = list(Course.objects.all())
        ctx['skills'] = skills = list(ctx['skills'])
        for sk in skills:
            sk.link = sk.course or match_course(sk.name, courses)
        ctx.update(statuses=Skill.STATUSES, current=self.request.GET.get('status', ''))
        return ctx


class CourseLinked:
    def form_valid(self, form):
        response = super().form_valid(form)
        if self.object.course_id:
            ensure_enrolled(self.request.user, self.object.course, skill=self.object)
        return response


class SkillCreate(CourseLinked, SaveView, CreateView):
    model, form_class, label, verb, success_url = Skill, SkillForm, 'skill', 'Added', reverse_lazy('skills')


class SkillUpdate(CourseLinked, SaveView, UpdateView):
    model, form_class, label, verb, success_url = Skill, SkillForm, 'skill', 'Updated', reverse_lazy('skills')


class SkillDelete(RemoveView):
    model, label, success_url = Skill, 'skill', reverse_lazy('skills')


class GoalList(Owned, ListView):
    model, template_name, context_object_name = Goal, 'tracker/goal_list.html', 'goals'

    def get_queryset(self):
        return super().get_queryset().select_related('skill')


class GoalCreate(SaveView, CreateView):
    model, form_class, label, verb, success_url = Goal, GoalForm, 'goal', 'Added', reverse_lazy('goals')


class GoalUpdate(SaveView, UpdateView):
    model, form_class, label, verb, success_url = Goal, GoalForm, 'goal', 'Updated', reverse_lazy('goals')


class GoalDelete(RemoveView):
    model, label, success_url = Goal, 'goal', reverse_lazy('goals')


@login_required
@require_POST
def goal_progress(request, pk):
    goal = get_object_or_404(Goal, pk=pk, user=request.user)
    try:
        value = int(request.POST.get('progress', ''))
        if not 0 <= value <= 100:
            raise ValueError
    except ValueError:
        messages.error(request, 'Enter a progress value between 0 and 100.')
        return redirect('goals')
    goal.progress = value
    goal.save(update_fields=['progress'])
    log(request.user, f'Goal "{goal}" is now {value}%' + (' (completed)' if value == 100 else ''))
    messages.success(request, 'Progress updated.')
    return redirect('goals')


class TaskList(Owned, ListView):
    model, template_name, context_object_name = Task, 'tracker/task_list.html', 'tasks'

    def get_queryset(self):
        qs = super().get_queryset().select_related('skill')
        view, kind = self.request.GET.get('view', 'pending'), self.request.GET.get('type', '')
        if view == 'pending':
            qs = qs.filter(completed=False)
        elif view == 'completed':
            qs = qs.filter(completed=True)
        return qs.filter(task_type=kind) if kind in ('daily', 'weekly') else qs

    def get_context_data(self, **kw):
        ctx = super().get_context_data(**kw)
        base = Task.objects.filter(user=self.request.user)
        ctx.update(view=self.request.GET.get('view', 'pending'), kind=self.request.GET.get('type', ''),
                   n_pending=base.filter(completed=False).count(), n_done=base.filter(completed=True).count())
        return ctx


class TaskCreate(SaveView, CreateView):
    model, form_class, label, verb, success_url = Task, TaskForm, 'task', 'Added', reverse_lazy('tasks')


class TaskUpdate(SaveView, UpdateView):
    model, form_class, label, verb, success_url = Task, TaskForm, 'task', 'Updated', reverse_lazy('tasks')


class TaskDelete(RemoveView):
    model, label, success_url = Task, 'task', reverse_lazy('tasks')



@login_required
def task_detail(request, pk):
    task = get_object_or_404(Task.objects.select_related('skill'), pk=pk, user=request.user)
    updates = task.daily_updates.all()
    today_update = task.daily_updates.filter(update_date=timezone.localdate()).first()
    update_rows = []
    def format_duration(seconds):
        hours, remainder = divmod(seconds, 3600)
        minutes = remainder // 60
        return f'{hours}h {minutes}m' if hours else f'{minutes}m'

    for entry in updates:
        seconds = sum(LearningSession.objects.filter(
            user=request.user, task=task, ended_at__isnull=False, started_at__date=entry.update_date
        ).values_list('duration_seconds', flat=True))
        update_rows.append({'entry': entry, 'time_label': format_duration(seconds)})
    active_session = LearningSession.objects.filter(user=request.user, task=task, ended_at__isnull=True).first()
    total_seconds = sum(task.learning_sessions.filter(ended_at__isnull=False).values_list('duration_seconds', flat=True))
    return render(request, 'tracker/task_detail.html', {
        'task': task, 'updates': updates, 'today_update': today_update, 'update_rows': update_rows, 'active_session': active_session,
        'total_time': format_duration(total_seconds), 'today': timezone.localdate(),
    })


@login_required
@require_POST
def task_daily_update(request, pk):
    task = get_object_or_404(Task, pk=pk, user=request.user)
    if task.completed:
        messages.error(request, 'This task is already marked complete. Reopen it before adding another update.')
        return redirect('task_detail', pk=task.pk)
    raw_date = request.POST.get('update_date') or timezone.localdate().isoformat()
    try:
        update_date = timezone.datetime.strptime(raw_date, '%Y-%m-%d').date()
    except (TypeError, ValueError):
        messages.error(request, 'Choose a valid update date.')
        return redirect('task_detail', pk=task.pk)
    if update_date > timezone.localdate():
        messages.error(request, 'You cannot submit a learning update for a future date.')
        return redirect('task_detail', pk=task.pk)
    learned = request.POST.get('what_learned', '').strip()
    if not learned:
        messages.error(request, 'Please describe what you learned today.')
        return redirect('task_detail', pk=task.pk)
    try:
        progress = int(request.POST.get('progress_percent', 0))
    except (TypeError, ValueError):
        progress = -1
    if not 0 <= progress <= 100:
        messages.error(request, 'Progress must be between 0 and 100.')
        return redirect('task_detail', pk=task.pk)
    DailyTaskUpdate.objects.update_or_create(
        task=task, update_date=update_date,
        defaults={
            'user': request.user, 'progress_percent': progress,
            'point_of_view': request.POST.get('point_of_view', '').strip()[:10000],
            'what_learned': learned[:10000],
            'practical_work': request.POST.get('practical_work', '').strip()[:10000],
        },
    )
    log(request.user, f'Updated learning task: {task.title} ({progress}% on {update_date})')
    messages.success(request, 'Your daily learning update has been saved.')
    return redirect('task_detail', pk=task.pk)


@login_required
@require_POST
def task_mark_complete(request, pk):
    task = get_object_or_404(Task, pk=pk, user=request.user)
    task.completed = True
    task.completed_at = timezone.now()
    task.save(update_fields=['completed', 'completed_at'])
    log(request.user, f'Completed learning task: {task.title}')
    messages.success(request, 'Task marked complete. Your daily learning history is preserved.')
    return redirect('task_detail', pk=task.pk)


@login_required
@require_POST
def task_reopen(request, pk):
    task = get_object_or_404(Task, pk=pk, user=request.user)
    task.completed = False
    task.completed_at = None
    task.save(update_fields=['completed', 'completed_at'])
    messages.success(request, 'Task reopened. You can continue adding daily updates.')
    return redirect('task_detail', pk=task.pk)

# ---------------------------------------------------------------------------
# Courses, roadmap and practical labs
# ---------------------------------------------------------------------------
def ensure_enrolled(user, course, skill=None):
    """Enrol the user in a course and keep one Skill linked to it."""
    enrolment, created = Enrollment.objects.get_or_create(user=user, course=course)
    if skill is None:
        skill = (Skill.objects.filter(user=user, course=course).first()
                 or Skill.objects.filter(user=user, name__iexact=course.title).first())
    if skill is None:
        skill = Skill(user=user, name=course.title, category=course.skill_category, priority=2)
    changed = skill.course_id != course.pk or skill.status == 'not_started' or not skill.pk
    skill.course = course
    if skill.status == 'not_started':
        skill.status = 'in_progress'
    if changed:
        skill.save()
    if created:
        log(user, f'Enrolled in course: {course.title}')
    return enrolment


def safe_next(request, fallback):
    nxt = request.POST.get('next', '')
    ok = url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()})
    return nxt if ok else fallback


def lab_row(user, lab):
    done, total = lab.progress_for(user)
    status = 'completed' if total and done >= total else 'in_progress' if done else 'not_started'
    return {'lab': lab, 'done': done, 'total': total, 'pct': round(100 * done / total) if total else 0, 'status': status}


def modules_with_state(user, course):
    done_ids = set(ModuleProgress.objects.filter(user=user, module__course=course).values_list('module_id', flat=True))
    modules = list(course.modules.all())
    for m in modules:
        m.done = m.pk in done_ids
    return modules


@login_required
def course_list(request):
    categories = sorted(set(Course.objects.values_list('category', flat=True)))
    current = request.GET.get('category', '')
    courses = Course.objects.prefetch_related('modules', 'labs')
    if current in categories:
        courses = courses.filter(category=current)
    enrolled = set(Enrollment.objects.filter(user=request.user).values_list('course_id', flat=True))
    items = [{'c': c, 'enrolled': c.pk in enrolled, 'progress': c.progress_for(request.user) if c.pk in enrolled else 0}
             for c in courses]
    return render(request, 'tracker/course_list.html', {'items': items, 'categories': categories, 'current': current})


@login_required
def course_detail(request, slug):
    course = get_object_or_404(Course, slug=slug)
    return render(request, 'tracker/course_detail.html', {
        'course': course, 'modules': modules_with_state(request.user, course),
        'labs': [lab_row(request.user, l) for l in course.labs.all()],
        'enrolled': Enrollment.objects.filter(user=request.user, course=course).exists(),
        'progress': course.progress_for(request.user)})


@login_required
@require_POST
def course_enroll(request, slug):
    course = get_object_or_404(Course, slug=slug)
    ensure_enrolled(request.user, course)
    messages.success(request, f'Enrolled in {course.title}. It was added to your skills.')
    return redirect('course_detail', slug=slug)


@login_required
def roadmap(request):
    rows = []
    for e in Enrollment.objects.filter(user=request.user).select_related('course'):
        rows.append({'course': e.course, 'progress': e.course.progress_for(request.user),
                     'modules': modules_with_state(request.user, e.course)})
    return render(request, 'tracker/roadmap.html', {'rows': rows})


@login_required
@require_POST
def module_toggle(request, pk):
    module = get_object_or_404(Module, pk=pk)
    ensure_enrolled(request.user, module.course)
    obj, created = ModuleProgress.objects.get_or_create(user=request.user, module=module)
    if created:
        log(request.user, f'Finished module: {module.title}')
    else:
        obj.delete()
    sync_course_skills(request.user, course=module.course, demote=True)
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'success': True})
    next_url = str(safe_next(request, reverse_lazy('roadmap'))).split('#', 1)[0]
    return redirect(f'{next_url}#mod-{module.pk}')


@login_required
def lab_list(request):
    tags = sorted(set(Lab.objects.values_list('tag', flat=True)))
    current = request.GET.get('tag', '')
    labs = Lab.objects.select_related('course')
    if current in tags:
        labs = labs.filter(tag=current)
    rows = [lab_row(request.user, l) for l in labs]
    return render(request, 'tracker/lab_list.html', {
        'rows': rows, 'tags': tags, 'current': current,
        'approved': sum(r['status'] == 'completed' for r in rows), 'total': len(rows)})


@login_required
def lab_detail(request, code):
    lab = get_object_or_404(Lab.objects.select_related('course'), code=code)
    lp = LabProgress.objects.filter(user=request.user, lab=lab).first() or LabProgress(user=request.user, lab=lab)
    done = lp.done_set
    steps = [{'i': i, 'text': t, 'done': i in done} for i, t in enumerate(lab.steps_list)]
    row = lab_row(request.user, lab)
    return render(request, 'tracker/lab_detail.html', {'lab': lab, 'steps': steps, 'notes': lp.notes, 'row': row})


@login_required
@require_POST
def lab_step(request, code, idx):
    lab = get_object_or_404(Lab.objects.select_related('course'), code=code)
    if not 0 <= idx < lab.step_count:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({'success': False, 'error': 'Invalid step.'}, status=400)
        return redirect('lab_detail', code=code)

    ensure_enrolled(request.user, lab.course)
    lp, _ = LabProgress.objects.get_or_create(user=request.user, lab=lab)
    done = lp.done_set
    was_complete = lp.is_complete
    done.symmetric_difference_update({idx})
    lp.set_done(done)
    lp.save()

    if lp.is_complete and not was_complete:
        log(request.user, f'Completed lab: {lab.code} {lab.title}')
    sync_course_skills(request.user, course=lab.course, demote=True)

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        row = lab_row(request.user, lab)
        return JsonResponse({
            'success': True,
            'step_done': idx in done,
            'done': row['done'],
            'total': row['total'],
            'percentage': row['pct'],
            'status': row['status'],
        })

    return redirect(reverse_lazy('lab_detail', args=[code]) + f'#step-{idx}')


@login_required
@require_POST
def lab_notes(request, code):
    lab = get_object_or_404(Lab, code=code)
    lp, _ = LabProgress.objects.get_or_create(user=request.user, lab=lab)
    lp.notes = request.POST.get('notes', '')[:5000]
    lp.save(update_fields=['notes', 'updated_at'])
    messages.success(request, 'Notes saved.')
    return redirect('lab_detail', code=code)


@login_required
@require_POST
def lab_reset(request, code):
    lab = get_object_or_404(Lab, code=code)
    LabProgress.objects.filter(user=request.user, lab=lab).update(done='')
    sync_course_skills(request.user, course=lab.course, demote=True)
    messages.success(request, 'Lab progress reset.')
    return redirect('lab_detail', code=code)


def _pdf_response(data, name):
    resp = HttpResponse(data, content_type='application/pdf')
    resp['Content-Disposition'] = f'attachment; filename="{name}.pdf"'
    return resp


@login_required
def lab_pdf(request, code):
    lab = get_object_or_404(Lab.objects.select_related('course'), code=code)
    sections = [
        ('1. Problem Statement', 'text', lab.problem), ('2. Required Environment', 'text', lab.environment),
        ('3. Prerequisites', 'text', lab.prerequisites), ('4. Step-by-step Procedure', 'numbered', lab.steps_list),
        ('5. Verified Execution Commands', 'code', lab.commands_list), ('6. Expected Result', 'text', lab.expected),
        ('7. Validation Instructions', 'text', lab.validation),
        ('8. Common Errors & Root Causes', 'list', [f'Error: {e}. Fix: {f}' for e, f in lab.errors_list]),
        ('9. Troubleshooting Workflow', 'list', lab.troubleshooting_list)]
    sub = f'{lab.code} | {lab.tag} | {lab.difficulty} | {lab.minutes} mins | Course: {lab.course.title}'
    return _pdf_response(render_pdf(lab.title, sub, sections), lab.code)


@login_required
def course_pdf(request, slug):
    course = get_object_or_404(Course, slug=slug)
    sections = [('Overview', 'text', course.summary),
                ('Learning Roadmap', 'numbered', [f'{m.title}: {m.summary}' if m.summary else m.title for m in course.modules.all()]),
                ('Practical Labs', 'list', [f'{l.code}: {l.title} ({l.minutes} mins)' for l in course.labs.all()])]
    sub = f'{course.get_level_display()} | {course.category} | about {course.hours} hours'
    return _pdf_response(render_pdf(course.title, sub, sections), course.slug)


@login_required
def learning_hub(request):
    active_session = LearningSession.objects.filter(user=request.user, ended_at__isnull=True).first()
    sessions = LearningSession.objects.filter(user=request.user).select_related('task')[:30]
    tasks = Task.objects.filter(user=request.user, completed=False).order_by('deadline')
    questions = CoordinatorQuestion.objects.filter(learner=request.user).select_related('coordinator')[:30]
    return render(request, 'tracker/learning_hub.html', {
        'active_session': active_session, 'sessions': sessions, 'questions': questions, 'tasks': tasks,
    })


@login_required
@require_POST
def learning_session_start(request):
    if LearningSession.objects.filter(user=request.user, ended_at__isnull=True).exists():
        messages.warning(request, 'You already have an active learning session. Stop it before starting another.')
        return redirect('learning_hub')
    task_id = request.POST.get('task')
    task = get_object_or_404(Task, pk=task_id, user=request.user, completed=False) if task_id else None
    topic = (request.POST.get('topic', '').strip() or (task.title if task else ''))
    if not topic:
        messages.error(request, 'Enter the topic you are studying.')
        return redirect('learning_hub')
    LearningSession.objects.create(user=request.user, task=task, topic=topic[:180])
    log(request.user, f'Started learning session: {topic[:150]}')
    return redirect('task_detail', pk=task.pk) if task else redirect('learning_hub')


@login_required
@require_POST
def learning_session_update(request, pk):
    session = get_object_or_404(LearningSession, pk=pk, user=request.user, ended_at__isnull=False)
    session.what_learned = request.POST.get('what_learned', '').strip()[:10000]
    session.practical_work = request.POST.get('practical_work', '').strip()[:10000]
    session.save(update_fields=['what_learned', 'practical_work'])
    messages.success(request, 'Learning journal entry saved.')
    return redirect('learning_hub')


@login_required
@require_POST
def learning_session_stop(request):
    session = get_object_or_404(LearningSession, user=request.user, ended_at__isnull=True)
    ended = timezone.now()
    session.ended_at = ended
    session.duration_seconds = max(0, int((ended - session.started_at).total_seconds()))
    session.save(update_fields=['ended_at', 'duration_seconds'])
    log(request.user, f'Finished learning: {session.topic} ({session.duration_seconds // 60} min)')
    return redirect('task_detail', pk=session.task_id) if session.task_id else redirect('learning_hub')


@login_required
@require_POST
def coordinator_question_answer(request, pk):
    question = get_object_or_404(CoordinatorQuestion, pk=pk, learner=request.user)
    answer = request.POST.get('answer', '').strip()
    if not answer:
        messages.error(request, 'Please write an answer before submitting.')
    else:
        question.answer = answer
        question.status = CoordinatorQuestion.STATUS_ANSWERED
        question.answered_at = timezone.now()
        question.save(update_fields=['answer', 'status', 'answered_at'])
        log(request.user, f'Answered coordinator question #{question.pk}')
        messages.success(request, 'Your answer was submitted to your coordinator.')
    return redirect('learning_hub')
