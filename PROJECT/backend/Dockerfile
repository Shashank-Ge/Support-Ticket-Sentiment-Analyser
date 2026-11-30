# Container image for the Support-Ticket Sentiment Classifier API (PRD stretch goal S2).
#
# Build from the PROJECT directory (NOT from backend/), because the image needs
# both backend/ and the package layout around it:
#   docker build -f backend/Dockerfile -t sentiment-api .
#   docker run -p 8000:8000 --env-file backend/.env sentiment-api
#
# Then: http://localhost:8000/docs

# python:3.11-slim per the PRD. "slim" drops the compilers and headers from the
# full image, cutting it by roughly 700MB; every dependency here ships prebuilt
# wheels, so nothing needs to compile at install time.
FROM python:3.11-slim

# PYTHONDONTWRITEBYTECODE: no .pyc files, which are useless in an immutable image.
# PYTHONUNBUFFERED: stream logs straight to stdout instead of buffering them,
# so `docker logs` shows output live rather than in delayed chunks.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Requirements are copied and installed BEFORE the application code, on purpose.
# Docker caches each layer and invalidates everything after the first changed
# one -- so with this order, editing a router reuses the cached dependency
# layer instead of reinstalling torch (a ~900MB download) on every build.
COPY backend/requirements.txt ./backend/requirements.txt

# Install the CPU-only torch build explicitly from PyTorch's index first. The
# default PyPI wheel pulls ~2.5GB of bundled CUDA libraries that are dead
# weight in a CPU container.
RUN pip install --no-cache-dir \
        --index-url https://download.pytorch.org/whl/cpu \
        torch==2.11.0 \
 && pip install --no-cache-dir -r backend/requirements.txt

# Application code and the trained baseline. The TF-IDF .pkl is small (456 KB)
# and committed to the repo, so it ships inside the image and the container
# can serve predictions immediately.
COPY backend/ ./backend/

# BERT's weights (~440MB) are NOT in the repo -- they are a build artifact
# excluded by .gitignore. Mount them at runtime instead of baking them in:
#   docker run -p 8000:8000 \
#     -v "$(pwd)/backend/saved_models/bert:/app/backend/saved_models/bert:ro" \
#     sentiment-api
# Without the mount the API still starts and serves the TF-IDF baseline, and
# returns HTTP 503 for BERT requests (see backend/model_registry.py).

# Run as a non-root user. A compromise in the web layer then cannot modify the
# application code or the model artifacts it serves.
RUN useradd --create-home --shell /usr/sbin/nologin appuser \
 && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

# --host 0.0.0.0 is required in a container: the default 127.0.0.1 binds only
# the container's loopback interface, so published ports would refuse
# connections. No --reload -- that is a development-only file watcher.
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
