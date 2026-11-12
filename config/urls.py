from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from core import urls as role_urls
from core import views as core_views

urlpatterns = [
    path("", core_views.home, name="home"),
    path("prihlasenie/", auth_views.LoginView.as_view(), name="login"),
    path("odhlasenie/", auth_views.LogoutView.as_view(), name="logout"),
    path("ziak/", include(role_urls.student_patterns)),
    path("vychovavatel/", include(role_urls.educator_patterns)),
    path("vratnica/", include(role_urls.gate_patterns)),
    path("zborovna/", include(role_urls.staffroom_patterns)),
    path("admin/", admin.site.urls),
]
