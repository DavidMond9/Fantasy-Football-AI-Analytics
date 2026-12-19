"""Shared Postgres settings for the API and migration CLI."""
from urllib.parse import urlsplit

import psycopg
from psycopg.rows import dict_row, tuple_row


def connect(url, *, mappings=False):
    local = urlsplit(url).hostname in ("localhost", "127.0.0.1", "::1")
    options = {} if local else {"sslmode": "require"}
    return psycopg.connect(url, connect_timeout=15, prepare_threshold=None,
                           row_factory=dict_row if mappings else tuple_row, **options)

