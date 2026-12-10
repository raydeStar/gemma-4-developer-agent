"""Append-only campaign attempts and teacher reservations; no launch authority."""
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import uuid


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'),
                      allow_nan=False)


def digest(body):
    return hashlib.sha256(body).hexdigest()


def require_sha(value):
    if not isinstance(value, str) or not re.fullmatch('[a-f0-9]{64}', value):
        raise ValueError('An exact SHA256 binding is required')
    return value


def nanos(value):
    if not isinstance(value, str):
        raise ValueError('Money must be an exact decimal string')
    number = Decimal(value)
    scaled = number * 1_000_000_000
    if not number.is_finite() or number < 0 or scaled != scaled.to_integral_value():
        raise ValueError('Nonnegative nanodollar precision required')
    if scaled > 2**62:
        raise ValueError('Amount exceeds ledger range')
    return int(scaled)


class CampaignLedger:
    """One bound ledger, ordered tasks, at most one teacher dispatch per task.

    The caller must separately establish eligibility and authorization and must
    retain this exact ledger path. A second arbitrary ledger is not a retry pass.
    """
    TABLES = ('meta', 'attempts', 'task_results', 'teacher_reservations',
              'teacher_dispatches', 'teacher_results')

    @classmethod
    def create(cls, directory, manifest):
        directory = Path(directory).absolute()
        cls.validate_manifest(manifest)
        directory.mkdir(parents=False, exist_ok=False)
        path = directory / 'attempts.sqlite3'
        raw = canonical(manifest)
        with sqlite3.connect(path) as db:
            db.execute('PRAGMA synchronous=FULL')
            db.execute('PRAGMA foreign_keys=ON')
            db.executescript('''
                CREATE TABLE meta (id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL);
                CREATE TABLE attempts (
                    task TEXT PRIMARY KEY, ordinal INTEGER NOT NULL UNIQUE,
                    attempt TEXT NOT NULL UNIQUE, binding TEXT NOT NULL, at_utc TEXT NOT NULL);
                CREATE TABLE task_results (
                    task TEXT PRIMARY KEY REFERENCES attempts(task), state TEXT NOT NULL,
                    receipt TEXT NOT NULL, at_utc TEXT NOT NULL);
                CREATE TABLE teacher_reservations (
                    task TEXT PRIMARY KEY REFERENCES attempts(task), request TEXT NOT NULL,
                    boundary TEXT NOT NULL, reserved INTEGER NOT NULL CHECK(reserved>=0),
                    at_utc TEXT NOT NULL);
                CREATE TABLE teacher_dispatches (
                    task TEXT PRIMARY KEY REFERENCES teacher_reservations(task),
                    request TEXT NOT NULL, at_utc TEXT NOT NULL);
                CREATE TABLE teacher_results (
                    task TEXT PRIMARY KEY REFERENCES teacher_reservations(task), state TEXT NOT NULL,
                    receipt TEXT NOT NULL, actual INTEGER CHECK(actual>=0),
                    breach INTEGER NOT NULL CHECK(breach IN (0,1)), at_utc TEXT NOT NULL);
            ''')
            db.execute('INSERT INTO meta VALUES (1,?)', (raw,))
            for table in cls.TABLES:
                for operation in ('UPDATE', 'DELETE'):
                    db.execute(f'''CREATE TRIGGER immutable_{table}_{operation}
                        BEFORE {operation} ON {table}
                        BEGIN SELECT RAISE(ABORT,'Historical ledger rows are immutable'); END''')
        return cls(directory, expected_manifest_sha256=digest(raw.encode()))

    @staticmethod
    def validate_manifest(manifest):
        if set(manifest) != {'schema', 'campaign', 'plan_sha256', 'admission_sha256',
                             'tasks', 'teacher_max_calls', 'teacher_cap_usd'} or type(manifest['schema']) is not int or manifest['schema'] != 1:
            raise ValueError('Explicit campaign manifest required')
        if not re.fullmatch('[a-zA-Z0-9_-]{1,120}', manifest['campaign']):
            raise ValueError('Invalid campaign identity')
        require_sha(manifest['plan_sha256'])
        require_sha(manifest['admission_sha256'])
        tasks = manifest['tasks']
        if (not isinstance(tasks, list) or not tasks
                or any(not isinstance(x, str) or not re.fullmatch('[a-zA-Z0-9_.-]{1,180}', x)
                       for x in tasks) or len(set(tasks)) != len(tasks)):
            raise ValueError('Unique frozen task identities required')
        if (type(manifest['teacher_max_calls']) is not int
                or not 0 <= manifest['teacher_max_calls'] <= len(tasks)):
            raise ValueError('Teacher calls cannot exceed scheduled tasks')
        nanos(manifest['teacher_cap_usd'])

    def __init__(self, directory, *, expected_manifest_sha256):
        self.path = Path(directory).absolute() / 'attempts.sqlite3'
        if not self.path.is_file() or self.path.is_symlink():
            raise ValueError('The existing canonical ledger is required')
        for parent in self.path.parents:
            if parent.is_symlink():
                raise ValueError('Ledger ancestor must not be a symbolic link')
        self.expected = require_sha(expected_manifest_sha256)
        with self.transaction() as db:
            self.manifest = self.bound_manifest(db)
            self.validate_manifest(self.manifest)

    def bound_manifest(self, db):
        rows = db.execute('SELECT body FROM meta WHERE id=1').fetchall()
        if len(rows) != 1 or digest(rows[0][0].encode()) != self.expected:
            raise ValueError('Campaign identity changed')
        return json.loads(rows[0][0])

    @contextmanager
    def transaction(self):
        # mode=rw refuses to manufacture a fresh database after a lost ledger.
        db = sqlite3.connect(self.path.as_uri() + '?mode=rw', uri=True, timeout=0)
        db.execute('PRAGMA synchronous=FULL')
        db.execute('PRAGMA foreign_keys=ON')
        try:
            db.execute('BEGIN IMMEDIATE')
            self.bound_manifest(db)
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def now():
        return datetime.now(timezone.utc).isoformat()

    def active(self, db, task, attempt):
        row = db.execute('SELECT attempt FROM attempts WHERE task=?', (task,)).fetchone()
        if row != (attempt,) or db.execute('SELECT 1 FROM task_results WHERE task=?', (task,)).fetchone():
            raise ValueError('A matching active task attempt is required')

    def claim_task(self, task, *, episode_binding_sha256):
        require_sha(episode_binding_sha256)
        with self.transaction() as db:
            manifest = self.bound_manifest(db)
            ordinal = len(db.execute('SELECT task FROM attempts').fetchall())
            if ordinal >= len(manifest['tasks']) or manifest['tasks'][ordinal] != task:
                raise ValueError('Task already claimed or out of frozen order')
            if ordinal != db.execute('SELECT count(*) FROM task_results').fetchone()[0]:
                raise ValueError('Previous task has no terminal receipt; do not restart or overlap it')
            attempt = str(uuid.uuid4())
            db.execute('INSERT INTO attempts VALUES (?,?,?,?,?)',
                       (task, ordinal, attempt, episode_binding_sha256, self.now()))
            return attempt

    def finish_task(self, task, attempt, *, state, receipt_sha256):
        if state not in ('COMPLETED', 'FAILED', 'ERROR', 'BLOCKED', 'INTERRUPTED'):
            raise ValueError('Unknown task outcome')
        require_sha(receipt_sha256)
        with self.transaction() as db:
            self.active(db, task, attempt)
            if db.execute('''SELECT 1 FROM teacher_reservations r LEFT JOIN teacher_results t
                             ON r.task=t.task WHERE r.task=? AND t.task IS NULL''', (task,)).fetchone():
                raise ValueError('Teacher reservation needs a terminal or explicit unknown receipt')
            db.execute('INSERT INTO task_results VALUES (?,?,?,?)',
                       (task, state, receipt_sha256, self.now()))

    def reserve_teacher(self, task, attempt, *, request_sha256, boundary_sha256, maximum_usd):
        require_sha(request_sha256)
        require_sha(boundary_sha256)
        reserve = nanos(maximum_usd)
        with self.transaction() as db:
            self.active(db, task, attempt)
            if db.execute('SELECT 1 FROM teacher_results WHERE breach=1').fetchone():
                raise ValueError('Cost envelope was breached; campaign teacher dispatch is closed')
            count = db.execute('SELECT count(*) FROM teacher_reservations').fetchone()[0]
            if count >= self.bound_manifest(db)['teacher_max_calls']:
                raise ValueError('Teacher request allowance exhausted')
            used = db.execute('''SELECT COALESCE(sum(CASE WHEN t.actual IS NULL
                          THEN r.reserved ELSE t.actual END),0)
                          FROM teacher_reservations r LEFT JOIN teacher_results t ON r.task=t.task''').fetchone()[0]
            if used + reserve > nanos(self.bound_manifest(db)['teacher_cap_usd']):
                raise ValueError('Reserve exceeds remaining teacher budget')
            db.execute('INSERT INTO teacher_reservations VALUES (?,?,?,?,?)',
                       (task, request_sha256, boundary_sha256, reserve, self.now()))

    def mark_dispatch(self, task, attempt, *, request_sha256):
        require_sha(request_sha256)
        with self.transaction() as db:
            self.active(db, task, attempt)
            row = db.execute('SELECT request FROM teacher_reservations WHERE task=?', (task,)).fetchone()
            if row != (request_sha256,) or db.execute('SELECT 1 FROM teacher_results WHERE task=?', (task,)).fetchone():
                raise ValueError('Dispatch differs from its active reservation')
            if db.execute('SELECT 1 FROM teacher_results WHERE breach=1').fetchone():
                raise ValueError('Teacher budget was breached')
            db.execute('INSERT INTO teacher_dispatches VALUES (?,?,?)',
                       (task, request_sha256, self.now()))

    def finish_teacher(self, task, attempt, *, state, receipt_sha256, actual_usd=None):
        allowed = ('RESPONSE_VALIDATED', 'RESPONSE_REJECTED', 'HTTP_ERROR',
                   'TRANSPORT_UNKNOWN', 'PRE_SEND_ERROR', 'CANCELLED_UNKNOWN')
        if state not in allowed:
            raise ValueError('Unknown teacher outcome')
        require_sha(receipt_sha256)
        actual = None if actual_usd is None else nanos(actual_usd)
        with self.transaction() as db:
            self.active(db, task, attempt)
            row = db.execute('SELECT reserved FROM teacher_reservations WHERE task=?', (task,)).fetchone()
            sent = db.execute('SELECT 1 FROM teacher_dispatches WHERE task=?', (task,)).fetchone()
            if row is None or (state == 'PRE_SEND_ERROR' and sent) or (state != 'PRE_SEND_ERROR' and not sent):
                raise ValueError('Teacher outcome differs from dispatch history')
            if actual is not None and state not in ('RESPONSE_VALIDATED', 'RESPONSE_REJECTED'):
                raise ValueError('Unknown transport/billing cannot release a reservation')
            breach = int(actual is not None and actual > row[0])
            db.execute('INSERT INTO teacher_results VALUES (?,?,?,?,?,?)',
                       (task, state, receipt_sha256, actual, breach, self.now()))

    def snapshot(self):
        with self.transaction() as db:
            attempts = [dict(zip(('task', 'attempt'), row)) for row in
                        db.execute('SELECT task,attempt FROM attempts ORDER BY ordinal')]
            count, reserved = db.execute('SELECT count(*),COALESCE(sum(reserved),0) FROM teacher_reservations').fetchone()
            effective = db.execute('''SELECT COALESCE(sum(CASE WHEN t.actual IS NULL
                THEN r.reserved ELSE t.actual END),0) FROM teacher_reservations r
                LEFT JOIN teacher_results t ON r.task=t.task''').fetchone()[0]
            return {'manifest_sha256': self.expected, 'scheduled': len(self.bound_manifest(db)['tasks']),
                    'attempts': attempts, 'terminal_tasks': db.execute('SELECT count(*) FROM task_results').fetchone()[0],
                    'teacher_reservations': count, 'reserved_nanos': reserved,
                    'effective_nanos': effective,
                    'teacher_dispatches': db.execute('SELECT count(*) FROM teacher_dispatches').fetchone()[0],
                    'teacher_results': db.execute('SELECT count(*) FROM teacher_results').fetchone()[0],
                    'cost_breach': bool(db.execute('SELECT 1 FROM teacher_results WHERE breach=1').fetchone())}
