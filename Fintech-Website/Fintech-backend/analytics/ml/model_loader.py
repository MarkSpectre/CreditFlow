"""Lazy, cached loader for the credit-model artifacts.

Returns ``None`` on any failure (missing folder, missing package, corrupt
file) so scoring can fall back to the rule-based engine — never crashes.
"""
import json
import threading
from pathlib import Path

from django.conf import settings

_lock = threading.Lock()
_cache = None

_CANDIDATE_DIRS = ('credit_artifacts', '')


def artifacts_dir():
    base = Path(settings.BASE_DIR) / 'ml_artifacts'
    for sub in _CANDIDATE_DIRS:
        candidate = base / sub if sub else base
        if (candidate / 'credit_model.json').exists():
            return candidate
    return base / 'credit_artifacts'


def load_artifacts():
    """Return {'model', 'calibrator', 'metadata'} or None on any failure."""
    global _cache
    with _lock:
        if _cache is not None:
            return _cache['ok'] or None
        try:
            import joblib
            import xgboost

            directory = artifacts_dir()
            model = xgboost.XGBClassifier()
            model.load_model(str(directory / 'credit_model.json'))
            calibrator = joblib.load(directory / 'calibrator.joblib')
            metadata = json.loads((directory / 'metadata.json').read_text(encoding='utf-8'))
            loaded = {'model': model, 'calibrator': calibrator, 'metadata': metadata}
            _cache = {'ok': loaded}
        except Exception:
            _cache = {'ok': None}
        return _cache['ok'] or None
