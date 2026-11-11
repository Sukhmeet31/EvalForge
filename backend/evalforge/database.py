from contextlib import contextmanager

from sqlalchemy import JSON, Column, Integer, MetaData, String, Table, create_engine, event


metadata = MetaData()
experiments = Table('experiments', metadata,
    Column('id', String, primary_key=True), Column('data', JSON, nullable=False))
assignments = Table('assignments', metadata,
    Column('id', String, primary_key=True), Column('ordinal', Integer, unique=True, nullable=False),
    Column('case_data', JSON, nullable=False), Column('a_key', String, nullable=False),
    Column('b_key', String, nullable=False), Column('status', String, nullable=False),
    Column('draft', JSON), Column('review', JSON), Column('submitted_at', String),
    Column('payload_hash', String), Column('receipt', JSON))


def open_database(url: str):
    if not url.startswith('sqlite:///'):
        raise ValueError('This milestone supports SQLite only.')
    engine = create_engine(url, connect_args={'check_same_thread': False, 'timeout': 15})

    @event.listens_for(engine, 'connect')
    def configure(connection, _):
        connection.execute('PRAGMA foreign_keys=ON')
        connection.execute('PRAGMA busy_timeout=15000')

    metadata.create_all(engine)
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
