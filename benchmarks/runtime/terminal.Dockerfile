FROM python:3.13.17-slim-bookworm
RUN useradd --uid 1000 --create-home agent && mkdir -p /seed /workspace /logs/agent /logs/verifier /logs/artifacts /tests /opt/runtime && chmod 1777 /workspace /logs /tmp
COPY terminal_tool.py /opt/runtime/terminal_tool.py
ENV HOME=/tmp PYTHONDONTWRITEBYTECODE=1
WORKDIR /workspace
USER 1000
CMD ["sleep", "infinity"]
