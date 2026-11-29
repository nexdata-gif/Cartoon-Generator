from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("new/", views.new_chat, name="new_chat"),
    path("chat/<int:session_id>/", views.chat, name="chat"),
    path("generate/", views.generate, name="generate"),
    path("regenerate/<int:gen_id>/", views.regenerate_view, name="regenerate"),
    path("download/<int:gen_id>/", views.download, name="download"),
    path("costs/", views.cost_log, name="costs"),
    path("cost-meter/", views.cost_meter, name="cost_meter"),
]
