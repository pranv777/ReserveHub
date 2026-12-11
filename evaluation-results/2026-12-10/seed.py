import uuid
from datetime import UTC, datetime, timedelta

import psycopg
from app.core.config import get_settings
from app.core.security import create_access_token

settings = get_settings()
with psycopg.connect(settings.database_url.replace('postgresql+psycopg://', 'postgresql://')) as db:
    users = [uuid.uuid4() for _ in range(50)]
    for user in users:
        db.execute('INSERT INTO profiles (id,email,email_verified_at) VALUES (%s,%s,now())', (user, f'{user}@perf.test'))
    start = datetime.now(UTC) + timedelta(days=1)
    for resource_index in range(50):
        resource_row = db.execute(
            'INSERT INTO resources (name) VALUES (%s) RETURNING id',
            (f'Performance room {resource_index}',),
        ).fetchone()
        if resource_row is None:
            raise RuntimeError('Resource insertion did not return an ID.')
        resource = resource_row[0]
        for slot_index in range(100):
            slot_start = start + timedelta(hours=slot_index)
            slot_row = db.execute(
                'INSERT INTO availability_slots (resource_id,start_at,end_at) '
                'VALUES (%s,%s,%s) RETURNING id',
                (resource, slot_start, slot_start + timedelta(hours=1)),
            ).fetchone()
            if slot_row is None:
                raise RuntimeError('Slot insertion did not return an ID.')
            slot = slot_row[0]
            if slot_index % 5 == 0:
                db.execute('INSERT INTO bookings (slot_id,user_id) VALUES (%s,%s)', (slot, users[(resource_index + slot_index) % len(users)]))
print(','.join(create_access_token(user, None)[0] for user in users))
