from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import agent_portable, agent_runner, agent_runs, catalog, portable, providers, runs, service, tasks
from .agent_schemas import AgentRunCreate
from .database import open_database
from .schemas import Draft, Finalize, Login, Submission
from .security import Sessions
from .seed import seed_database
from .run_schemas import CatalogCreate, ExperimentCreate


def create_app(database_url: str, owner_key: str) -> FastAPI:
    engine = open_database(database_url)
    seed_database(engine)
    catalog.seed_catalog(engine)
    sessions = Sessions(owner_key, lambda: runs.reviewer_keys(engine))

    @asynccontextmanager
    async def lifespan(app):
        yield
        engine.dispose()

    app = FastAPI(title='EvalForge', lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=['localhost', '127.0.0.1', 'testserver'])
    owner, reviewer = Depends(sessions.require('owner')), Depends(sessions.require('reviewer'))

    @app.middleware('http')
    async def protect_requests(request: Request, call_next):
        if request.method in {'POST', 'PUT', 'PATCH', 'DELETE'}:
            origin = request.headers.get('origin')
            if origin and origin != f'{request.url.scheme}://{request.url.netloc}':
                return JSONResponse({'detail': 'Request origin is not allowed.'}, status_code=403)
            limit = 32 * 1024 * 1024 if request.url.path in {'/api/import', '/api/agent-import'} else 1024 * 1024 if request.url.path == '/api/catalog' else 65536
            if len(await request.body()) > limit:
                return JSONResponse({'detail': 'Request body is too large.'}, status_code=413)
        response = await call_next(request)
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        if request.url.path.startswith('/api/'):
            response.headers['Cache-Control'] = 'no-store'
        return response

    @app.get('/api/health')
    def health():
        return {'status': 'ok', 'milestone': 3}

    @app.get('/api/tasks', dependencies=[owner])
    def task_catalog():
        return {'items': tasks.list_tasks()}

    @app.get('/api/agent-capabilities', dependencies=[owner])
    def agent_capabilities():
        return agent_runner.capabilities()

    @app.get('/api/agent-runs', dependencies=[owner])
    def agent_run_list():
        return agent_runs.listing(engine)

    @app.post('/api/agent-runs', dependencies=[owner])
    def agent_run_create(body: AgentRunCreate):
        return agent_runs.create_run(engine, body)

    @app.get('/api/agent-runs/{run_id}', dependencies=[owner])
    def agent_run_detail(run_id: str):
        return agent_runs.get_run(engine, run_id)

    @app.post('/api/agent-runs/{run_id}/cancel', dependencies=[owner])
    def agent_run_cancel(run_id: str):
        return agent_runs.cancel(engine, run_id)

    @app.post('/api/agent-runs/{run_id}/retry/{trial_id}', dependencies=[owner])
    def agent_run_retry(run_id: str, trial_id: str):
        return agent_runs.retry(engine, run_id, trial_id)

    @app.get('/api/agent-runs/{run_id}/export', dependencies=[owner])
    def agent_run_export(run_id: str):
        return JSONResponse(agent_portable.export_bundle(engine, run_id), headers={'Content-Disposition': 'attachment; filename="evalforge-agent-evidence.json"'})

    @app.post('/api/agent-import', dependencies=[owner])
    def agent_run_import(body: dict):
        return agent_portable.import_bundle(engine, body)

    @app.get('/api/agent-runs/{run_id}/artifacts/{trial_id}/{name}', dependencies=[owner])
    def agent_artifact(run_id: str, trial_id: str, name: str):
        content, media = agent_runs.artifact(engine, run_id, trial_id, name)
        return Response(content=content, media_type=media, headers={'Content-Disposition': f'attachment; filename="{name}"'})

    @app.get('/api/catalog', dependencies=[owner])
    def catalog_list():
        return catalog.listing(engine)

    @app.post('/api/catalog', dependencies=[owner])
    def catalog_publish(body: CatalogCreate):
        return catalog.publish(engine, body)

    @app.get('/api/experiments', dependencies=[owner])
    def experiments_list():
        return runs.list_experiments(engine)

    @app.post('/api/experiments', dependencies=[owner])
    def experiment_create(body: ExperimentCreate):
        return runs.create_experiment(engine, body)

    @app.get('/api/experiments/{experiment_id}', dependencies=[owner])
    def experiment_detail(experiment_id: str):
        return runs.get_experiment(engine, experiment_id)

    @app.get('/api/providers/ollama', dependencies=[owner])
    def ollama_inventory():
        return providers.local_inventory()

    @app.post('/api/experiments/{experiment_id}/cancel', dependencies=[owner])
    def experiment_cancel(experiment_id: str):
        return runs.cancel(engine, experiment_id)

    @app.post('/api/experiments/{experiment_id}/retry/{trial_id}', dependencies=[owner])
    def experiment_retry(experiment_id: str, trial_id: str):
        return runs.retry(engine, experiment_id, trial_id)

    @app.post('/api/experiments/{experiment_id}/open-review', dependencies=[owner])
    def experiment_open_review(experiment_id: str):
        return runs.open_review(engine, experiment_id)

    @app.get('/api/experiments/{experiment_id}/export', dependencies=[owner])
    def experiment_export(experiment_id: str):
        return JSONResponse(portable.export_bundle(engine, experiment_id), headers={'Content-Disposition': 'attachment; filename="evalforge-experiment.json"'})

    @app.post('/api/import', dependencies=[owner])
    def experiment_import(body: dict):
        return portable.import_bundle(engine, body)

    @app.post('/api/session')
    def login(body: Login, response: Response, request: Request):
        previous = request.cookies.get('evalforge_session')
        token, role = sessions.login(body.key)
        sessions.active.pop(previous, None)
        response.set_cookie('evalforge_session', token, httponly=True, samesite='strict',
                            secure=request.url.scheme == 'https', max_age=8 * 60 * 60)
        return {'role': role}

    @app.get('/api/session')
    def session(request: Request):
        return {'role': sessions.role(request)}

    @app.delete('/api/session')
    def logout(request: Request, response: Response):
        sessions.active.pop(request.cookies.get('evalforge_session'), None)
        response.delete_cookie('evalforge_session')
        return {'signed_out': True}

    @app.get('/api/workspace', dependencies=[owner])
    def workspace(experiment_id: str = 'pilot-01'):
        return service.workspace(engine, experiment_id)

    @app.get('/api/assignments', dependencies=[reviewer])
    def assignments(request: Request):
        return service.list_assignments(engine, sessions.experiment_id(request))

    @app.get('/api/assignments/{assignment_id}', dependencies=[reviewer])
    def assignment(assignment_id: str, request: Request):
        return service.blind_assignment(engine, assignment_id, sessions.experiment_id(request))

    @app.put('/api/assignments/{assignment_id}/draft', dependencies=[reviewer])
    def draft(assignment_id: str, body: Draft, request: Request):
        return service.save_draft(engine, assignment_id, body.data.model_dump(exclude_unset=True), sessions.experiment_id(request))

    @app.post('/api/assignments/{assignment_id}/submit', dependencies=[reviewer])
    def submit(assignment_id: str, body: Submission, request: Request):
        return service.submit_review(engine, assignment_id, body, sessions.experiment_id(request))

    @app.post('/api/finalize', dependencies=[owner])
    def finalize(body: Finalize, experiment_id: str = 'pilot-01'):
        return service.finalize(engine, body.abandon_pending, experiment_id)

    @app.get('/api/report', dependencies=[owner])
    def report(experiment_id: str = 'pilot-01'):
        return service.report(engine, experiment_id)

    @app.get('/api/export', dependencies=[owner])
    def export(experiment_id: str = 'pilot-01'):
        body = service.export_records(engine) if experiment_id == 'pilot-01' else portable.export_bundle(engine, experiment_id)
        return JSONResponse(body, headers={'Content-Disposition': 'attachment; filename="evalforge-evidence.json"'})

    frontend = Path(__file__).resolve().parents[2] / 'frontend' / 'dist'
    if frontend.is_dir():
        app.mount('/', StaticFiles(directory=frontend, html=True), name='frontend')
    return app
