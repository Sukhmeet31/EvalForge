FROM mcr.microsoft.com/playwright/python:v1.64.1-noble
RUN pip install --no-cache-dir playwright==1.64.1 pyee==14.0.0 greenlet==3.5.6 typing-extensions==4.16.0 && mkdir -p /seed /workspace /logs/agent /logs/verifier /logs/artifacts /tests /opt/runtime && chmod 1777 /workspace /logs /tmp
COPY browser_target.py browser_bridge.py agent_actions.py /opt/runtime/
ENV HOME=/tmp PYTHONDONTWRITEBYTECODE=1
WORKDIR /workspace
USER 1000
CMD ["sleep", "infinity"]
