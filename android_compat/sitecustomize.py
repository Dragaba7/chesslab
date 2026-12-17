"""Android restricts some /proc hardware queries; keep engine startup usable."""
import os
from types import SimpleNamespace
import psutil

_memory = psutil.virtual_memory
_cpu = psutil.cpu_count

def memory():
    try:
        return _memory()
    except OSError:
        try:
            total = os.sysconf('SC_PHYS_PAGES') * os.sysconf('SC_PAGE_SIZE')
            if total <= 0:
                raise ValueError('Unavailable memory size')
        except (OSError, ValueError):
            total = 2 * 1024**3  # Conservative budgeting fallback, not a measured value.
        return SimpleNamespace(total=total)

def cpu_count(logical=True):
    try:
        return _cpu(logical=logical)
    except OSError:
        return os.cpu_count() or 1

psutil.virtual_memory = memory
psutil.cpu_count = cpu_count
