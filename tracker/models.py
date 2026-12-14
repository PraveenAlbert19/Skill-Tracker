from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

User = settings.AUTH_USER_MODEL


class Skill(models.Model):
    CATEGORIES = [
        ('programming', 'Programming'), ('web', 'Web Development'),
        ('data', 'Data & AI'), ('database', 'Databases'),
        ('tools', 'Tools & DevOps'), ('soft', 'Soft Skills'), ('other', 'Other'),
    ]
    PRIORITIES = [(1, 'Low'), (2, 'Medium'), (3, 'High')]
    STATUSES = [('not_started', 'Not Started'), ('in_progress', 'In Progress'), ('completed', 'Completed')]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='skills')
    name = models.CharField(max_length=100)
    category = models.CharField(max_length=20, choices=CATEGORIES, default='programming')
    priority = models.PositiveSmallIntegerField(choices=PRIORITIES, default=2)
    status = models.CharField(max_length=20, choices=STATUSES, default='not_started')
    description = models.TextField(blank=True)
    course = models.ForeignKey('Course', null=True, blank=True, on_delete=models.SET_NULL, related_name='skills')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-priority', 'name']
        unique_together = [('user', 'name')]

    def __str__(self):
        return self.name

    @property
    def progress(self):
        """Completed skills are 100%. Otherwise the average of goal progress; with no goals,
        the linked course progress; then the share of tasks completed; otherwise 0."""
        if self.status == 'completed':
            return 100
        goals = list(self.goals.all())
        if goals:
            return round(sum(g.progress for g in goals) / len(goals))
        if self.course_id:
            return self.course.progress_for(self.user_id)
        tasks = list(self.tasks.all())
        if tasks:
            return round(100 * sum(t.completed for t in tasks) / len(tasks))
        return 0


class Goal(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='goals')
    skill = models.ForeignKey(Skill, on_delete=models.CASCADE, related_name='goals')
    title = models.CharField(max_length=150)
    target_date = models.DateField()
    progress = models.PositiveSmallIntegerField(default=0, validators=[MinValueValidator(0), MaxValueValidator(100)])
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['progress', 'target_date']

    def __str__(self):
        return self.title

    @property
    def is_completed(self):
        return self.progress >= 100

    @property
    def is_overdue(self):
        return not self.is_completed and self.target_date < timezone.localdate()


class Task(models.Model):
    TYPES = [('daily', 'Daily'), ('weekly', 'Weekly')]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='tasks')
    skill = models.ForeignKey(Skill, on_delete=models.SET_NULL, null=True, blank=True, related_name='tasks')
    title = models.CharField(max_length=150)
    point_of_view = models.TextField(blank=True, help_text='Your personal approach, expectations or reason for learning this.')
    task_type = models.CharField(max_length=10, choices=TYPES, default='daily')
    deadline = models.DateField()
    completed = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['completed', 'deadline']

    def __str__(self):
        return self.title

    @property
    def is_overdue(self):
        return not self.completed and self.deadline < timezone.localdate()


class Activity(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='activities')
    message = models.CharField(max_length=255)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'activities'

    def __str__(self):
        return self.message


# ---------------------------------------------------------------------------
# Learning content (shared, managed in admin) and per-user learning progress
# ---------------------------------------------------------------------------
def _lines(text):
    return [l.strip() for l in text.splitlines() if l.strip()]


class Course(models.Model):
    LEVELS = [('beginner', 'Beginner'), ('intermediate', 'Intermediate'), ('advanced', 'Advanced')]
    slug = models.SlugField(unique=True)
    title = models.CharField(max_length=120)
    category = models.CharField(max_length=40)
    level = models.CharField(max_length=15, choices=LEVELS, default='beginner')
    summary = models.TextField()
    hours = models.PositiveSmallIntegerField(default=10)
    accent = models.CharField(max_length=7, default='#3d6bff', help_text='Hex colour, e.g. #3d6bff')
    skill_category = models.CharField(max_length=20, choices=Skill.CATEGORIES, default='programming')
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['order', 'title']

    def __str__(self):
        return self.title

    def progress_for(self, user):
        total = self.modules.count() + self.labs.count()
        if not total:
            return 0
        mods = ModuleProgress.objects.filter(user=user, module__course=self).count()
        labs = sum(lp.is_complete for lp in LabProgress.objects.filter(user=user, lab__course=self).select_related('lab'))
        return round(100 * (mods + labs) / total)


class Module(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='modules')
    order = models.PositiveSmallIntegerField(default=1)
    title = models.CharField(max_length=150)
    summary = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ['course', 'order']

    def __str__(self):
        return f'{self.course.title}: {self.title}'


class Lab(models.Model):
    """One practical lab. List fields are stored one item per line;
    errors use 'Error text || Fix text' on each line."""
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='labs')
    code = models.CharField(max_length=20, unique=True)
    title = models.CharField(max_length=200)
    tag = models.CharField(max_length=40, help_text='Filter tag, e.g. Linux, AWS, Docker')
    difficulty = models.CharField(max_length=30, default='Fundamentals')
    minutes = models.PositiveSmallIntegerField(default=45)
    problem = models.TextField()
    environment = models.TextField()
    prerequisites = models.TextField()
    steps = models.TextField(help_text='One step per line')
    commands = models.TextField(help_text='One command per line')
    expected = models.TextField()
    validation = models.TextField()
    errors = models.TextField(help_text='One per line: Error || Fix')
    troubleshooting = models.TextField(help_text='One item per line')
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['order', 'code']

    def __str__(self):
        return f'{self.code} {self.title}'

    @property
    def steps_list(self):
        return _lines(self.steps)

    @property
    def step_count(self):
        return len(self.steps_list)

    @property
    def commands_list(self):
        return _lines(self.commands)

    @property
    def troubleshooting_list(self):
        return _lines(self.troubleshooting)

    @property
    def errors_list(self):
        out = []
        for line in _lines(self.errors):
            err, _, fix = line.partition('||')
            out.append((err.strip(), fix.strip()))
        return out

    def progress_for(self, user):
        lp = LabProgress.objects.filter(user=user, lab=self).first()
        done = len(lp.done_set & set(range(self.step_count))) if lp else 0
        return done, self.step_count


class Enrollment(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='enrollments')
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='enrollments')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [('user', 'course')]
        ordering = ['created_at']


class ModuleProgress(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    module = models.ForeignKey(Module, on_delete=models.CASCADE)

    class Meta:
        unique_together = [('user', 'module')]


class LabProgress(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    lab = models.ForeignKey(Lab, on_delete=models.CASCADE, related_name='progress')
    done = models.TextField(blank=True, default='')  # comma-separated completed step indexes
    notes = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [('user', 'lab')]

    @property
    def done_set(self):
        return {int(i) for i in self.done.split(',') if i.strip().isdigit()}

    def set_done(self, values):
        self.done = ','.join(str(i) for i in sorted(values))

    @property
    def is_complete(self):
        n = self.lab.step_count
        return n > 0 and len(self.done_set & set(range(n))) >= n


class Profile(models.Model):
    ROLE_LEARNER = 'learner'
    ROLE_COORDINATOR = 'coordinator'
    ROLE_CHOICES = [
        (ROLE_LEARNER, 'Learner'),
        (ROLE_COORDINATOR, 'Coordinator'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default=ROLE_LEARNER)

    def __str__(self):
        return f'{self.user.username} ({self.get_role_display()})'


class CoordinatorAssignment(models.Model):
    coordinator = models.ForeignKey(User, on_delete=models.CASCADE, related_name='learner_assignments')
    learner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='coordinator_assignments')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['learner__username']
        constraints = [
            models.UniqueConstraint(fields=['coordinator', 'learner'], name='unique_coordinator_learner'),
            models.CheckConstraint(condition=~models.Q(coordinator=models.F('learner')), name='no_self_coordinator_assignment'),
        ]

    def clean(self):
        from django.core.exceptions import ValidationError
        super().clean()
        if self.coordinator_id and self.learner_id:
            coordinator_role = Profile.objects.filter(user_id=self.coordinator_id, role=Profile.ROLE_COORDINATOR).exists()
            learner_role = Profile.objects.filter(user_id=self.learner_id, role=Profile.ROLE_LEARNER).exists()
            if not coordinator_role:
                raise ValidationError({'coordinator': 'The selected user must have the coordinator role.'})
            if not learner_role:
                raise ValidationError({'learner': 'The selected user must have the learner role.'})
        if self.coordinator_id and self.coordinator_id == self.learner_id:
            raise ValidationError('A coordinator cannot be assigned to themselves.')

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.coordinator} → {self.learner}'

class LearningSession(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='learning_sessions')
    task = models.ForeignKey('Task', null=True, blank=True, on_delete=models.SET_NULL, related_name='learning_sessions')
    topic = models.CharField(max_length=180)
    what_learned = models.TextField(blank=True)
    practical_work = models.TextField(blank=True)
    started_at = models.DateTimeField(default=timezone.now)
    ended_at = models.DateTimeField(null=True, blank=True)
    duration_seconds = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['-started_at']

    @property
    def is_active(self):
        return self.ended_at is None

    @property
    def duration_label(self):
        seconds = self.duration_seconds
        hours, remainder = divmod(seconds, 3600)
        minutes = remainder // 60
        if hours:
            return f'{hours}h {minutes}m'
        return f'{minutes}m'


class CoordinatorQuestion(models.Model):
    STATUS_PENDING = 'pending'
    STATUS_ANSWERED = 'answered'
    STATUS_CHOICES = [(STATUS_PENDING, 'Pending'), (STATUS_ANSWERED, 'Answered')]

    coordinator = models.ForeignKey(User, on_delete=models.CASCADE, related_name='questions_asked')
    learner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='coordinator_questions')
    question = models.TextField()
    daily_update = models.ForeignKey('DailyTaskUpdate', null=True, blank=True, on_delete=models.SET_NULL, related_name='coordinator_questions')
    answer = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=STATUS_PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    answered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']



class DailyTaskUpdate(models.Model):
    """One durable progress and reflection entry per task per calendar day."""
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='daily_updates')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='daily_task_updates')
    update_date = models.DateField(default=timezone.localdate)
    progress_percent = models.PositiveSmallIntegerField(
        default=0, validators=[MinValueValidator(0), MaxValueValidator(100)]
    )
    point_of_view = models.TextField(blank=True, help_text='Your thoughts, understanding or reflection for this day.')
    what_learned = models.TextField()
    practical_work = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-update_date', '-updated_at']
        constraints = [
            models.UniqueConstraint(fields=['task', 'update_date'], name='unique_daily_task_update'),
        ]

    def __str__(self):
        return f'{self.task.title} — {self.update_date}'
