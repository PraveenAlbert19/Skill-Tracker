from django.contrib import admin
from .models import Activity, CoordinatorAssignment, Course, Enrollment, Goal, Lab, Module, Profile, Skill, Task, LearningSession, CoordinatorQuestion


class ModuleInline(admin.TabularInline):
    model, extra = Module, 1


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'level', 'hours', 'order')
    prepopulated_fields = {'slug': ('title',)}
    inlines = [ModuleInline]


@admin.register(Lab)
class LabAdmin(admin.ModelAdmin):
    list_display = ('code', 'title', 'course', 'tag', 'minutes')
    list_filter = ('course', 'tag')


for m in (Skill, Goal, Task, Activity, Enrollment):
    admin.site.register(m)


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'role')
    list_filter = ('role',)
    search_fields = ('user__username',)


@admin.register(CoordinatorAssignment)
class CoordinatorAssignmentAdmin(admin.ModelAdmin):
    list_display = ('coordinator', 'learner', 'created_at')
    list_filter = ('coordinator',)
    search_fields = ('coordinator__username', 'learner__username')
    autocomplete_fields = ('coordinator', 'learner')


@admin.register(LearningSession)
class LearningSessionAdmin(admin.ModelAdmin):
    list_display = ('user', 'topic', 'started_at', 'ended_at', 'duration_seconds')
    list_filter = ('started_at',)
    search_fields = ('user__username', 'topic')


@admin.register(CoordinatorQuestion)
class CoordinatorQuestionAdmin(admin.ModelAdmin):
    list_display = ('learner', 'coordinator', 'status', 'created_at', 'answered_at')
    list_filter = ('status', 'created_at')
    search_fields = ('learner__username', 'coordinator__username', 'question', 'answer')
    readonly_fields = ('created_at', 'answered_at')
