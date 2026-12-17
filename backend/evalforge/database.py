from contextlib import contextmanager

from sqlalchemy import JSON, Column, Float, Integer, MetaData, String, Table, UniqueConstraint, create_engine, event, inspect


metadata = MetaData()
experiments = Table('experiments', metadata,
    Column('id', String, primary_key=True), Column('data', JSON, nullable=False))
assignments = Table('review_assignments', metadata,
    Column('id', String, primary_key=True), Column('experiment_id', String, nullable=False, default='pilot-01'),
    Column('ordinal', Integer, nullable=False),
    Column('case_data', JSON, nullable=False), Column('a_key', String, nullable=False),
    Column('b_key', String, nullable=False), Column('status', String, nullable=False),
    Column('draft', JSON), Column('review', JSON), Column('submitted_at', String),
    Column('payload_hash', String), Column('receipt', JSON),
    UniqueConstraint('experiment_id', 'ordinal'))
versions = Table('versions', metadata,
    Column('id', String, primary_key=True), Column('kind', String, nullable=False),
    Column('hash', String, nullable=False), Column('data', JSON, nullable=False))
review_revisions = Table('review_revisions', metadata,
    Column('assignment_id', String, primary_key=True),
    Column('revision', Integer, primary_key=True),
    Column('data', JSON, nullable=False))
trials = Table('trials', metadata,
    Column('id', String, primary_key=True), Column('experiment_id', String, nullable=False, index=True),
    Column('case_id', String, nullable=False), Column('config_id', String, nullable=False),
    Column('repetition', Integer, nullable=False), Column('attempt', Integer, nullable=False),
    Column('status', String, nullable=False), Column('lease_until', Float), Column('worker_id', String),
    Column('data', JSON, nullable=False),
    UniqueConstraint('experiment_id', 'case_id', 'config_id', 'repetition', 'attempt'))
migrations = Table('schema_migrations', metadata, Column('id', String, primary_key=True))
agent_runs = Table('agent_runs', metadata,
    Column('id', String, primary_key=True), Column('data', JSON, nullable=False))
agent_trials = Table('agent_trials', metadata,
    Column('id', String, primary_key=True), Column('run_id', String, nullable=False, index=True),
    Column('task_id', String, nullable=False), Column('config_id', String, nullable=False),
    Column('repetition', Integer, nullable=False), Column('attempt', Integer, nullable=False),
    Column('status', String, nullable=False), Column('lease_until', Float), Column('worker_id', String),
    Column('data', JSON, nullable=False),
    UniqueConstraint('run_id', 'task_id', 'config_id', 'repetition', 'attempt'))


def open_database(url: str):
    if not url.startswith('sqlite:///'):
        raise ValueError('This milestone supports SQLite only.')
    engine = create_engine(url, connect_args={'check_same_thread': False, 'timeout': 15})

    @event.listens_for(engine, 'connect')
    def configure(connection, _):
        connection.execute('PRAGMA foreign_keys=ON')
        connection.execute('PRAGMA busy_timeout=15000')

    with transaction(engine) as connection:
        metadata.create_all(connection)
        if inspect(connection).has_table('assignments') and not connection.exec_driver_sql(
                "SELECT id FROM schema_migrations WHERE id='assignments-v2'").first():
            connection.exec_driver_sql('''INSERT INTO review_assignments
                (id, experiment_id, ordinal, case_data, a_key, b_key, status, draft, review, submitted_at, payload_hash, receipt)
                SELECT id, 'pilot-01', ordinal, case_data, a_key, b_key, status, draft, review, submitted_at, payload_hash, receipt FROM assignments''')
            connection.execute(migrations.insert().values(id='assignments-v2'))
    return engine


@contextmanager
def transaction(engine):
    """Serialize state transitions so submit/finalize cannot race each other."""
    with engine.connect() as connection:
        connection.exec_driver_sql('BEGIN IMMEDIATE')
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
