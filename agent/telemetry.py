"""Opt-in metadata-only model call logs, propagated into subagent threads."""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
import json
from pathlib import Path
import threading

_sink = ContextVar('llm_log_sink', default=None)
_lock = threading.Lock()

@contextmanager
def capture_calls(path, thread_id):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    token = _sink.set((path, thread_id))
    try:
        yield
    finally:
        _sink.reset(token)

def record_call(**fields):
    sink = _sink.get()
    if sink is None:
        return
    path, thread_id = sink
    entry = {'timestamp': datetime.now(timezone.utc).isoformat(), 'thread_id': thread_id, **fields}
    with _lock:
        with path.open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(entry, ensure_ascii=False) + '\n')
