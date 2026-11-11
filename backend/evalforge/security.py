import secrets
import time

from fastapi import HTTPException, Request


class Sessions:
    def __init__(self, owner_key, reviewer_key):
        if len(owner_key) < 32:
            raise ValueError('The owner key must contain at least 32 characters.')
        self.owner_key, self.reviewer_key = owner_key, reviewer_key
        self.active = {}

    def login(self, key):
        self.active = {token: session for token, session in self.active.items() if session['expires'] > time.time()}
        supplied = key.encode('utf-8')
        experiment_id = None
        if secrets.compare_digest(supplied, self.owner_key.encode('utf-8')):
            role = 'owner'
        else:
            candidates = self.reviewer_key() if callable(self.reviewer_key) else [('pilot-01', self.reviewer_key)]
            experiment_id = next((identifier for identifier, candidate in candidates if secrets.compare_digest(supplied, candidate.encode('utf-8'))), None)
            role = 'reviewer' if experiment_id else None
        if role is None:
            raise HTTPException(401, 'That access key is not valid.')
        if len(self.active) >= 1000:
            raise HTTPException(429, 'Too many active sessions. Try again later.')
        token = secrets.token_urlsafe(32)
        self.active[token] = {'role': role, 'experiment_id': experiment_id, 'expires': time.time() + 8 * 60 * 60}
        return token, role

    def role(self, request: Request):
        session = self.active.get(request.cookies.get('evalforge_session', ''))
        if not session or session['expires'] <= time.time():
            raise HTTPException(401, 'Sign in with your local access key.')
        return session['role']

    def require(self, role):
        def dependency(request: Request):
            if self.role(request) != role:
                raise HTTPException(403, 'This action requires a different workspace role.')
        return dependency

    def experiment_id(self, request):
        self.role(request)
        return self.active[request.cookies.get('evalforge_session')]['experiment_id']
