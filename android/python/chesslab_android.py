"""Entry point the Android app calls to start Chess Lab inside its own process."""
import os
import sys
import types

_port = None


def _install_psutil_shim():
    """psutil is only used for CPU and memory sizes; os gives both on Android."""
    try:
        import psutil  # noqa: F401
        return
    except ImportError:
        pass

    def virtual_memory():
        try:
            total = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
        except (OSError, ValueError):
            total = 0
        return types.SimpleNamespace(total=total if total > 0 else 2 * 1024**3)

    def cpu_count(logical=True):
        return os.cpu_count() or 1

    sys.modules["psutil"] = types.SimpleNamespace(virtual_memory=virtual_memory, cpu_count=cpu_count)


def start(stockfish_path):
    """Start the board and engines once; later calls return the same port."""
    global _port
    if _port is None:
        os.environ["STOCKFISH_EXECUTABLE"] = stockfish_path
        os.environ["CHESSLAB_INPROCESS"] = "1"
        os.environ["CHESSLAB_EMBEDDED"] = "1"
        _install_psutil_shim()
        from webapp.server import serve_in_background
        _port = serve_in_background()
    return _port
