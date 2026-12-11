"""Temporary timing instrumentation for the isolated investigation API."""

import atexit
import json
import os
import threading
import time
from pathlib import Path

from sqlalchemy import event

from app.db.session import get_engine
from app.main import app


engine = get_engine()
original_connect = engine.connect
lock = threading.Lock()
measurements = {'connection_acquire_ms': [], 'sql_execute_ms': []}


def timed_connect(*args, **kwargs):
    start = time.perf_counter()
    try:
        return original_connect(*args, **kwargs)
    finally:
        with lock:
            measurements['connection_acquire_ms'].append(
                (time.perf_counter() - start) * 1000
            )


engine.connect = timed_connect


@event.listens_for(engine, 'before_cursor_execute')
def before_execute(connection, cursor, statement, parameters, context, executemany):
    context.investigation_start = time.perf_counter()


@event.listens_for(engine, 'after_cursor_execute')
def after_execute(connection, cursor, statement, parameters, context, executemany):
    with lock:
        measurements['sql_execute_ms'].append(
            (time.perf_counter() - context.investigation_start) * 1000
        )


def save_measurements():
    with lock:
        snapshot = {key: list(values) for key, values in measurements.items()}
    snapshot['pool_status'] = engine.pool.status()
    snapshot['pid'] = os.getpid()
    run_name = os.environ['INVESTIGATION_RUN']
    output = Path('/results') / f'{run_name}-timing-{os.getpid()}.json'
    temporary = output.with_suffix('.tmp')
    temporary.write_text(json.dumps(snapshot))
    temporary.replace(output)


def periodically_save():
    while True:
        time.sleep(1)
        save_measurements()


atexit.register(save_measurements)
threading.Thread(target=periodically_save, daemon=True).start()
