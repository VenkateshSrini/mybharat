FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
# agent-framework-anthropic is currently preview; install with --pre before the rest.
# The --pre flag is scoped to this single RUN step and doesn't affect other packages
# because pip resolves already-installed packages before upgrading them.
RUN pip install --no-cache-dir --pre agent-framework-anthropic && \
    pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 7860
ENV PYTHONUNBUFFERED=1
CMD ["python", "app.py"]
