from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select

from .database import transaction, versions
from .run_schemas import CatalogCreate, Dataset, RubricVersion
from .seed import RUBRIC, digest
from .fixtures import fixture_sets


def publish(engine, body: CatalogCreate):
    try:
        data = (Dataset if body.kind == 'dataset' else RubricVersion).model_validate(body.data).model_dump()
    except ValidationError as error:
        raise HTTPException(422, str(error)) from None
    fingerprint = digest(data)
    entry = {'id': f'{body.kind}-{fingerprint}', 'kind': body.kind, 'hash': fingerprint, 'data': data}
    with transaction(engine) as connection:
        if not connection.execute(select(versions.c.id).where(versions.c.id == entry['id'])).first():
            connection.execute(versions.insert().values(**entry))
    return entry


def seed_catalog(engine):
    for cases, name, version in zip(fixture_sets(), ('Everyday reasoning', 'EvalForge 50'), ('1.0', '1.1'), strict=True):
        inputs = [{**{k: v for k, v in case.items() if k != 'responses'}, 'provenance': 'original_evalforge_case'} for case in cases]
        publish(engine, CatalogCreate(kind='dataset', data={'name': name, 'version': version, 'cases': inputs}))
    publish(engine, CatalogCreate(kind='rubric', data=RUBRIC))


def listing(engine):
    with engine.connect() as connection:
        return {'items': [dict(row) for row in connection.execute(select(versions).order_by(versions.c.id)).mappings()]}


def get_version(connection, identifier, kind):
    item = connection.execute(select(versions).where(versions.c.id == identifier, versions.c.kind == kind)).mappings().first()
    if item is None:
        raise HTTPException(422, f'Select an existing {kind} version.')
    return dict(item)
