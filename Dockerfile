FROM node:26-bookworm-slim AS frontend
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci
COPY tsconfig.json vite.config.ts playwright.config.ts ./
COPY frontend ./frontend
COPY backend/evalforge/data ./backend/evalforge/data
COPY benchmarks/tasks ./benchmarks/tasks
RUN npm run build

FROM python:3.13.17-slim-bookworm
WORKDIR /app
COPY pyproject.toml README.md requirements-dev.lock ./
COPY backend ./backend
COPY benchmarks ./benchmarks
RUN pip install --no-cache-dir -r requirements-dev.lock && pip install --no-cache-dir --no-deps -e .
COPY --from=frontend /build/frontend/dist ./frontend/dist
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
CMD ["python", "-m", "evalforge.hosted"]
