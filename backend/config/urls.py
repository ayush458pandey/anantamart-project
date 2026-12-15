from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.sitemaps.views import sitemap
from apps.users.views import CookieTokenObtainPairView, CookieTokenRefreshView
from apps.products.sitemaps import ProductSitemap, StaticViewSitemap

# Served by the API so the list is always in step with the catalogue. The
# frontend proxies /sitemap.xml here (see frontend/api/sitemap.js).
sitemaps = {
    'static': StaticViewSitemap,
    'products': ProductSitemap,
}

urlpatterns = [
    path('admin/', admin.site.urls),
    path('chaining/', include('smart_selects.urls')),

    # --- SEO ---
    # Absolute URLs are built from the storefront origin, not the API host.
    path(
        'sitemap.xml',
        sitemap,
        {'sitemaps': sitemaps},
        name='django.contrib.sitemaps.views.sitemap',
    ),

    # --- Versioned API (recommended) ---
    path('api/v1/', include('config.api_urls')),

    # --- Legacy unversioned API (kept for backward compatibility) ---
    # TODO: Deprecate once frontend migrates to /api/v1/
    path('api/token/', CookieTokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/token/refresh/', CookieTokenRefreshView.as_view(), name='token_refresh'),
    path('api/user/', include('apps.users.urls')), 
    
    # --- Orders ---
    path('api/orders/', include('apps.orders.urls')),

    # ✅ MOVED UP: Cart & Core must be checked BEFORE Products
    path('api/', include('apps.cart.urls')),
    path('api/', include('core.urls')),

    # 👇 PRODUCTS MUST BE LAST (because it has "catch-all" patterns)
    path('api/', include('apps.products.urls')),

    # --- Restricted AI API (token-authenticated, scope-gated) ---
    path('api/ai/v1/', include('apps.ai_access.urls')),

    # --- Staff-only AI draft review (JWT + is_staff) ---
    path('api/admin/', include('apps.products.draft_urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)