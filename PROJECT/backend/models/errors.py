"""Exception types shared by the model wrappers and the API layer.

These live in their own module so that `backend.routers.*` can catch them
without importing torch (and therefore without paying a multi-second import
cost in modules that only need to map an error to an HTTP status code).

The mapping to HTTP responses is PRD section 8.3:
  ModelNotLoadedError  -> 503 Service Unavailable ("Model not loaded yet")
  InferenceError       -> 500 Internal Server Error ("Model inference failure")
  InvalidInputError    -> 400 Bad Request          ("Empty or invalid input text")
"""

from __future__ import annotations


class ModelError(Exception):
    """Base class, so a caller can catch every model-layer failure at once."""


class ModelNotLoadedError(ModelError):
    """A model's artifacts are missing or unreadable, so it cannot serve requests.

    Raised at construction time, not at predict time. This distinction is the
    whole point of the class: BERT fine-tuning takes ~2 hours on CPU, so the API
    is routinely started while `saved_models/bert/` is still empty. The app must
    boot anyway and serve TF-IDF and /health, reporting `bert_model_loaded:
    false`, rather than refusing to start. See main.py's lifespan handler.
    """


class InferenceError(ModelError):
    """A loaded model raised while predicting.

    Genuinely unexpected -- a loaded model predicting on a non-empty string
    should not fail -- so this exists to convert a stack trace into a clean 500
    instead of leaking internals to the client.
    """


class InvalidInputError(ModelError):
    """The text was empty or whitespace-only.

    Checked in the model wrapper rather than only in pydantic, so that the
    guarantee holds for any caller -- including the training self-tests and
    the evaluation script, which never go through FastAPI.
    """
