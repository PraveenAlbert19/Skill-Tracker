from pathlib import Path

_STATIC = Path(__file__).resolve().parent / 'static' / 'tracker'


def assets(request):
    """Version string for CSS/JS URLs so browsers never reuse a stale copy after an update."""
    stamps = [int(p.stat().st_mtime) for p in _STATIC.rglob('*') if p.suffix in ('.css', '.js')]
    return {'asset_v': max(stamps, default=0)}
