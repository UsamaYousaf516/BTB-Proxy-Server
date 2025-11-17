from django.urls import path, re_path
from .views import fatsecret_proxy
from .auth_view import get_access_token
from .glofox import glofox_proxy

urlpatterns = [
   # ✅ Authentication
   path('auth/token/', get_access_token, name='get_access_token'),

   # ✅ Glofox Proxy (match anything starting with glofox/)
   re_path(r'^glofox/(?P<version>[^/]+)/(?P<path>.*)$', glofox_proxy, name='glofox_proxy'),
   # ✅ FatSecret Proxy (Placed at the end to prevent conflicts)
   re_path(r'^(?P<method_path>[\w\-/]+)/$', fatsecret_proxy, name='fatsecret_proxy'),
]