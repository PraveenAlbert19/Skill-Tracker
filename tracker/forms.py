import hmac

from django import forms
from django.conf import settings
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.utils import timezone

from .models import Course, Goal, Profile, Skill, Task

DATE = forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')


class ScopedForm(forms.ModelForm):
    """Styles inputs and limits the skill dropdown to the current user's skills."""

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if user is not None and 'skill' in self.fields:
            self.fields['skill'].queryset = Skill.objects.filter(user=user)
        for f in self.fields.values():
            f.widget.attrs['class'] = 'input'


class CourseSelect(forms.Select):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.category_map = {}

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex=subindex, attrs=attrs)
        raw_value = getattr(value, 'value', value)
        instance = getattr(value, 'instance', None)
        if raw_value not in (None, ''):
            category = self.category_map.get(str(raw_value))
            if category is None and instance is not None:
                category = instance.skill_category
            if category:
                option['attrs']['data-category'] = category
        return option


class SkillForm(ScopedForm):
    class Meta:
        model = Skill
        fields = ['course', 'name', 'category', 'priority', 'status', 'description']
        widgets = {'course': CourseSelect(), 'description': forms.Textarea(attrs={'rows': 3})}
        labels = {'course': 'Linked course (optional)'}
        help_texts = {'course': 'Pick a course to get its roadmap and practical labs.'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['course'].queryset = Course.objects.all()
        self.fields['course'].empty_label = 'None (custom skill)'
        self.course_categories = {str(c.pk): c.skill_category for c in Course.objects.all()}
        self.fields['course'].widget.category_map = self.course_categories

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        qs = Skill.objects.filter(user=self.user, name__iexact=name).exclude(pk=self.instance.pk)
        if self.user and qs.exists():
            raise forms.ValidationError('You are already tracking a skill with this name.')
        return name


class GoalForm(ScopedForm):
    class Meta:
        model = Goal
        fields = ['skill', 'title', 'target_date', 'progress']
        widgets = {'target_date': DATE}
        help_texts = {'progress': 'Percent complete, 0 to 100.'}

    def clean_target_date(self):
        d = self.cleaned_data['target_date']
        if not self.instance.pk and d < timezone.localdate():
            raise forms.ValidationError('Choose a target date today or later.')
        return d


class TaskForm(ScopedForm):
    class Meta:
        model = Task
        fields = ['title', 'skill', 'task_type', 'deadline', 'point_of_view']
        widgets = {'deadline': DATE, 'point_of_view': forms.Textarea(attrs={'rows': 4})}

    def clean_deadline(self):
        d = self.cleaned_data['deadline']
        if not self.instance.pk and d < timezone.localdate():
            raise forms.ValidationError('Choose a deadline today or later.')
        return d


class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=True)
    coordinator_access_code = forms.CharField(required=False, label='Coordinator access code', widget=forms.PasswordInput(attrs={'autocomplete': 'off'}))
    account_type = forms.ChoiceField(
        choices=[(Profile.ROLE_LEARNER, 'Learner'), (Profile.ROLE_COORDINATOR, 'Coordinator')],
        initial=Profile.ROLE_LEARNER,
        required=False,
        label='Register as',
    )
    class Meta:
        model = User
        fields = ['username', 'email', 'password1', 'password2', 'account_type', 'coordinator_access_code']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for f in self.fields.values():
            f.widget.attrs['class'] = 'input'

    def clean_account_type(self):
        return self.cleaned_data.get('account_type') or Profile.ROLE_LEARNER

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('account_type') == Profile.ROLE_COORDINATOR:
            expected = getattr(settings, 'JOSTEL_COORDINATOR_SECRET', '')
            supplied = cleaned.get('coordinator_access_code', '').strip()
            if not expected:
                self.add_error('coordinator_access_code', 'Coordinator registration is currently unavailable. Contact the administrator.')
            elif not supplied or not hmac.compare_digest(supplied.encode('utf-8'), expected.encode('utf-8')):
                self.add_error('coordinator_access_code', 'The coordinator access code is incorrect.')
        return cleaned

    def clean_email(self):
        # One verified email address may be shared by multiple username-based accounts.
        return self.cleaned_data['email'].strip().lower()

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            profile, _ = Profile.objects.get_or_create(user=user)
            profile.role = self.cleaned_data['account_type']
            profile.save(update_fields=['role'])
        return user
