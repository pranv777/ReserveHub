"""Capture and explain the SQL emitted by the existing listing services."""

import json
from pathlib import Path

from sqlalchemy import event, select

from app.db.session import get_engine, get_sessionmaker
from app.models.profile import Profile
from app.services.bookings import list_my_bookings
from app.services.slots import list_slots


engine = get_engine()
results = {}
with get_sessionmaker()() as session:
    user = session.execute(
        select(Profile).where(Profile.email.like('%@perf.test')).limit(1)
    ).scalar_one()
    statements = []

    def capture(connection, cursor, statement, parameters, context, executemany):
        statements.append((statement, parameters))

    event.listen(engine, 'before_cursor_execute', capture)
    for name, page in [('availability_first_page', 1), ('availability_page_100', 100)]:
        statements.clear()
        list_slots(
            session, user, page, 20, resource_id=None, start_from=None,
            start_to=None, location=None, category=None, available_only=True,
            include_inactive=False,
        )
        results[name] = list(statements)
    statements.clear()
    list_my_bookings(session, user, 1, 20, 'all')
    results['booking_history_first_page'] = list(statements)
    event.remove(engine, 'before_cursor_execute', capture)

    plans = {}
    connection = session.connection()
    for name, queries in results.items():
        plans[name] = []
        for statement, parameters in queries:
            samples = []
            plan = None
            for _ in range(10):
                plan = connection.exec_driver_sql(
                    'EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) ' + statement,
                    parameters,
                ).scalar_one()[0]
                samples.append(plan['Execution Time'])
            plans[name].append({
                'sql': statement,
                'execution_ms_samples': samples,
                'mean_execution_ms': sum(samples) / len(samples),
                'last_plan': plan,
            })

    samples = []
    for _ in range(10):
        plan = connection.exec_driver_sql(
            'EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) '
            'SELECT count(*) FROM bookings WHERE user_id = %(user_id)s',
            {'user_id': user.id},
        ).scalar_one()[0]
        samples.append(plan['Execution Time'])
    plans['booking_history_count_without_joins'] = [{
        'sql': 'SELECT count(*) FROM bookings WHERE user_id = :user_id',
        'execution_ms_samples': samples,
        'mean_execution_ms': sum(samples) / len(samples),
        'last_plan': plan,
    }]

Path('/results/query-plans.json').write_text(json.dumps(plans, indent=2))
for name, queries in plans.items():
    print(name, [round(query['mean_execution_ms'], 3) for query in queries])
