from django.urls import path

from . import coordinator_views as v

app_name = 'coordinator'
urlpatterns = [
    path('login/', v.coordinator_login, name='login'),
    path('', v.learner_list, name='overview'),
    path('learners/<int:learner_id>/', v.learner_detail, name='learner_detail'),
    path('learners/<int:learner_id>/ask/', v.ask_learner_question, name='ask_question'),
]
