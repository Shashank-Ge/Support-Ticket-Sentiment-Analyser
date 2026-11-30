"""Shared pytest fixtures for the API tests.

The key decision here is that the tests run against the REAL loaded models
rather than mocks. For this project that is the right call: the thing most
worth testing is that the trained artifact on disk actually loads and serves
correct-looking predictions, and a mocked classifier would pass even if the
.pkl were missing or corrupt. The models load once per test session, so the
cost is paid a single time.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.model_registry import registry


@pytest.fixture(scope="session")
def client():
    """A TestClient with the app's real startup/shutdown lifecycle run.

    Using TestClient as a context manager is what triggers the lifespan
    handler. Without the `with`, FastAPI never runs startup, the model
    registry stays empty, and every prediction test would get a misleading
    503 -- a genuinely easy mistake to make and a confusing one to debug.

    Session-scoped so the (slow) model load happens once for the whole run.
    """
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def tfidf_available(client) -> bool:
    """Whether the TF-IDF baseline actually loaded.

    Depends on `client` so the app's startup has already run by the time this
    is evaluated.
    """
    return registry.tfidf is not None


@pytest.fixture(scope="session")
def bert_available(client) -> bool:
    """Whether the fine-tuned BERT model actually loaded.

    Used to skip (not fail) BERT tests while fine-tuning is still running --
    roughly an hour on CPU, during which the weights legitimately do not exist.
    """
    return registry.bert is not None
