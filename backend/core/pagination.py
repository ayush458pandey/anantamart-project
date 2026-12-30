"""
Pagination classes for AnantaMart.
"""
from rest_framework.pagination import PageNumberPagination


class CataloguePagination(PageNumberPagination):
    """PageNumberPagination that lets the catalogue request a larger page.

    The storefront needs the whole catalogue to run its client-side filters,
    so it asks for ``?page_size=1000`` and gets everything in one round trip
    instead of walking six pages. The cap keeps an anonymous caller from
    asking for an unbounded page.
    """

    page_size = 100
    page_size_query_param = 'page_size'
    max_page_size = 1000
