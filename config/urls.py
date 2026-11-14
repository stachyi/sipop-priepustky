from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.templatetags.static import static
from django.urls import include, path
from django.views.generic import RedirectView

from accounts.auth import SipopLoginView
from core import pwa
from core import urls as role_urls
from core import views as core_views
from notifications import views as notification_views

urlpatterns = [
    path("", core_views.home, name="home"),
    path("prihlasenie/", SipopLoginView.as_view(), name="login"),
    path("odhlasenie/", auth_views.LogoutView.as_view(), name="logout"),
    path("ziak/", include(role_urls.student_patterns)),
    path("vychovavatel/", include(role_urls.educator_patterns)),
    path("vratnica/", include(role_urls.gate_patterns)),
    path("zborovna/", include(role_urls.staffroom_patterns)),
    path("upozornenia/", notification_views.notification_list, name="notifications"),
    path("upozornenia/push/", notification_views.push_subscribe, name="push_subscribe"),
    path("manifest.webmanifest", pwa.manifest, name="manifest"),
    path("sw.js", pwa.service_worker, name="service_worker"),
    path("offline/", pwa.offline, name="offline"),
    path("admin/", admin.site.urls),
    # prehliadače a roboty žiadajú /favicon.ico automaticky – inak by v logoch pribúdali 404
    path("favicon.ico", RedirectView.as_view(url=static("icons/favicon.png"), permanent=True)),
]
