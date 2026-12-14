"""
API v1 URL configuration.
All versioned API routes are defined here.
"""
from django.urls import path, include
from apps.users.views import CookieTokenObtainPairView, CookieTokenRefreshView

urlpatterns = [
    # --- Auth & User ---
    path('token/', CookieTokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('token/refresh/', CookieTokenRefreshView.as_view(), name='token_refresh'),
    path('user/', include('apps.users.urls')),

    # --- Orders ---
    path('orders/', include('apps.orders.urls')),

    # Cart & Core must be checked BEFORE Products
    path('', include('apps.cart.urls')),
    path('', include('core.urls')),

    # Products MUST BE LAST (has catch-all patterns)
    path('', include('apps.products.urls')),

    # --- Restricted AI API (token-authenticated, scope-gated) ---
    path('ai/v1/', include('apps.ai_access.urls')),

    # --- Staff-only AI draft review (JWT + is_staff) ---
    path('admin/', include('apps.products.draft_urls')),
]