"""DBNavi experimental read-only reference implementation."""
import re

__version__ = '0.5.0a12'


def display_version():
    """Translate supported PEP 440 package versions to their SemVer source label."""
    match = re.fullmatch(r'(\d+\.\d+\.\d+)(?:(a|b|rc)(\d+))?', __version__)
    if not match:
        raise ValueError('Unsupported DBNavi package version format')
    base, phase, number = match.groups()
    if phase is None:
        return base
    return base + '-' + {'a':'alpha', 'b':'beta', 'rc':'rc'}[phase] + '.' + number
