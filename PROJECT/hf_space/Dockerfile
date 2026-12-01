# Container image for the BERT inference Space (Hugging Face Spaces' Docker SDK).
#
# HF Spaces builds this Dockerfile directly and routes traffic to the port
# named by this Space's README.md frontmatter (`app_port: 7860`) -- both
# must agree, which is why EXPOSE and the final CMD both hardcode 7860.

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/tmp/huggingface

WORKDIR /app

COPY requirements.txt ./requirements.txt

# CPU-only torch first (see requirements.txt's comment), then everything else.
RUN pip install --no-cache-dir \
        --index-url https://download.pytorch.org/whl/cpu \
        torch==2.11.0 \
 && pip install --no-cache-dir -r requirements.txt

COPY app.py ./app.py

# Non-root, UID 1000: Hugging Face Spaces runs containers under a restricted
# user by convention, and a stray root process is flagged. HF_HOME points at
# /tmp (writable by anyone) rather than the default ~/.cache/huggingface,
# which would not be writable by a non-root user with no real $HOME set.
RUN useradd --create-home --uid 1000 --shell /usr/sbin/nologin appuser \
 && mkdir -p /tmp/huggingface \
 && chown -R appuser:appuser /app /tmp/huggingface
USER appuser

EXPOSE 7860

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "7860"]
