"""Every throttle scope a view declares must have a rate in every settings module.

`ScopedRateThrottle` raises `ImproperlyConfigured` at request time when the
scope is missing from `DEFAULT_THROTTLE_RATES`, which surfaces as a 500 on the
login and register endpoints. That is exactly what happened when the API booted
with `config.settings.base` (which only declared the `ai_token` scope).

Run with:
    python -m pytest tests/test_throttle_scopes.py -v
"""
import ast
import pathlib

import pytest

BACKEND = pathlib.Path(__file__).resolve().parent.parent
SETTINGS_DIR = BACKEND / 'config' / 'settings'
APPS_DIR = BACKEND / 'apps'


def _parse(path):
    """Parse a Python file, tolerating a UTF-8 BOM."""
    return ast.parse(path.read_text(encoding='utf-8-sig'))


def _declared_scopes():
    """Collect every `throttle_scope = '...'` literal used by a view."""
    scopes = set()
    for path in APPS_DIR.rglob('*.py'):
        tree = _parse(path)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Assign):
                continue
            for target in node.targets:
                if (
                    isinstance(target, ast.Name)
                    and target.id == 'throttle_scope'
                    and isinstance(node.value, ast.Constant)
                    and isinstance(node.value.value, str)
                ):
                    scopes.add(node.value.value)
    return scopes


def _rates_in(settings_file):
    """Read DEFAULT_THROTTLE_RATES keys out of a settings module."""
    tree = _parse(settings_file)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if (
                isinstance(target, ast.Name)
                and target.id == 'REST_FRAMEWORK'
                and isinstance(node.value, ast.Dict)
            ):
                for key, value in zip(node.value.keys, node.value.values):
                    if (
                        isinstance(key, ast.Constant)
                        and key.value == 'DEFAULT_THROTTLE_RATES'
                        and isinstance(value, ast.Dict)
                    ):
                        return {
                            k.value for k in value.keys
                            if isinstance(k, ast.Constant)
                        }
    return set()


def test_views_declare_at_least_one_scope():
    """Guard against the collector silently finding nothing."""
    assert _declared_scopes(), 'no throttle_scope found in apps/'


@pytest.mark.parametrize(
    'settings_name',
    ['base', 'development', 'production', 'testing'],
)
def test_every_declared_scope_has_a_rate(settings_name):
    settings_file = SETTINGS_DIR / f'{settings_name}.py'
    if not settings_file.exists():
        pytest.skip(f'{settings_name}.py not present')

    missing = _declared_scopes() - _rates_in(settings_file)
    assert not missing, (
        f'{settings_name}.py is missing throttle rates for: {sorted(missing)}'
    )
