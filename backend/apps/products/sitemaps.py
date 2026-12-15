"""Sitemaps for the public storefront.

Generated from the database rather than checked in as a static file, so a new
product is discoverable as soon as it is published. A hand-maintained
sitemap.xml had drifted to 7 static URLs while the catalogue held hundreds of
products.

Only publicly visible rows are listed: inactive products, products in an
inactive category, and AI drafts awaiting review are all excluded, because the
storefront hides them too. Listing a URL that returns "not found" to a crawler
is worse than omitting it.

Categories and brands are deliberately absent. The SPA has no route for them —
browsing state lives in React state, and `?brand=` is consumed and then stripped
from the URL by Home.jsx. There is no stable URL to list until those views are
URL-backed.
"""
from django.contrib.sitemaps import Sitemap

from .models import Product

# The storefront origin. Django would otherwise build absolute URLs from the
# request host, which is api.ananta-mart.in — the wrong site for a crawler.
STOREFRONT_DOMAIN = 'ananta-mart.in'


class StorefrontSitemap(Sitemap):
    """Base class that pins absolute URLs to the storefront, not the API host."""

    def get_domain(self, site=None):
        return STOREFRONT_DOMAIN

    def get_protocol(self, protocol=None):
        # Always https: the site is HTTPS-only, and the request may arrive over
        # http behind a proxy, which would otherwise emit http:// URLs.
        return 'https'


def _public_products():
    """Products the storefront will actually render."""
    return (
        Product.objects.filter(
            is_active=True,
            category__is_active=True,
        )
        .exclude(draft_status='pending')
        .exclude(draft_status='rejected')
    )


class ProductSitemap(StorefrontSitemap):
    changefreq = 'weekly'
    priority = 0.8

    def items(self):
        return _public_products().only('slug', 'updated_at')

    def location(self, obj):
        return f'/product/{obj.slug}'

    def lastmod(self, obj):
        return obj.updated_at


class StaticViewSitemap(StorefrontSitemap):
    """The marketing pages that exist as real routes in the SPA."""

    changefreq = 'monthly'

    # (path, priority)
    PAGES = [
        ('/', 1.0),
        ('/about', 0.6),
        ('/careers', 0.4),
        ('/press', 0.4),
        ('/blog', 0.5),
        ('/privacy-policy', 0.3),
        ('/terms-of-service', 0.3),
    ]

    def items(self):
        return self.PAGES

    def location(self, item):
        return item[0]

    def priority(self, item):
        return item[1]
