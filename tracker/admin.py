from django.contrib import admin
from .models import Activity, Course, Enrollment, Goal, Lab, Module, Skill, Task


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
