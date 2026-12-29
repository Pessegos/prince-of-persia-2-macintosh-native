"""Identify the running game from the version supplied to the packager."""

from functools import lru_cache
import json
import re

from pop2.paths import CODE_DIR, PROJECT_DIR


@lru_cache(maxsize=1)
def build_tag(project):
    # Prefer the embedded copy. The project directory can be a separate
    # folder for player data, particularly when running from an app bundle.
    for path in (CODE_DIR / 'build-info.json', project / 'BUILD-INFO.json'):
        try:
            tag = json.loads(path.read_text(encoding='utf-8'))['version']
        except FileNotFoundError:
            continue
        except (OSError, ValueError, TypeError, KeyError):
            return ''
        if isinstance(tag, str) and 0 < len(tag) <= 64:
            return tag
        return ''
    return ''


def release_version(project):
    """Keep numbered releases and their suffixes, omitting the Git tag prefix."""
    tag = build_tag(project)
    if re.search(r'-dev(?:[._-]|$)', tag, re.IGNORECASE):
        return ''
    match = re.fullmatch(r'[vV]?([0-9]+(?:\.[0-9]+)+(?:-[A-Za-z0-9][A-Za-z0-9._-]*)?)', tag)
    return match[1] if match else ''


def about_label(project=None):
    version = release_version(project if project is not None else PROJECT_DIR)
    return f'Version {version}' if version else 'Development build'


def game_title(*, with_guard):
    title = 'Prince of Persia 2 Macintosh Native'
    if not with_guard:
        title += ' - Animation Preview'
    return title if release_version(PROJECT_DIR) else title + ' (WIP)'
