"""Holds the process-wide, load-once model instances (PRD section 7.3).

Why a registry instead of module-level globals in each router: the routers need
to ask "is BERT available?" and get a straight answer without triggering a
load, and the startup sequence needs to attempt both loads and tolerate one of
them failing. Centralising that makes both trivial, and makes the whole thing
substitutable in tests.
"""

from __future__ import annotations

import logging

from backend.models.errors import ModelNotLoadedError

logger = logging.getLogger(__name__)


class ModelRegistry:
    """A container for the loaded classifiers, populated once at app startup.

    `load_all()` is deliberately failure-tolerant per model. BERT fine-tuning
    takes about an hour on CPU, so the API is routinely started before its
    weights exist; a startup that aborted in that case would make the whole
    project undemonstrable until training finished. Instead the failure is
    recorded, /health reports `bert_model_loaded: false`, and any request that
    actually needs BERT gets the PRD's documented 503.
    """

    def __init__(self) -> None:
        self.tfidf = None
        self.bert = None
        # Kept so /health and the startup log can explain *why* a model is
        # missing, rather than just that it is.
        self.load_errors: dict[str, str] = {}

    def load_all(self) -> None:
        """Attempt to load every model. Never raises."""
        self._load_tfidf()
        self._load_bert()

    def _load_tfidf(self) -> None:
        # Imported lazily so that a missing/corrupt sklearn install cannot stop
        # the module from being imported at all (e.g. during test collection).
        from backend.models.tfidf_baseline import TFIDFClassifier

        try:
            self.tfidf = TFIDFClassifier()
            logger.info("TF-IDF baseline loaded from %s", self.tfidf.pipeline_path)
        except ModelNotLoadedError as exc:
            self.load_errors["tfidf"] = str(exc)
            logger.warning("TF-IDF baseline NOT loaded: %s", exc)

    def _load_bert(self) -> None:
        from backend.config import (
            BERT_ONNX_REPO_ID,
            BERT_SPACE_API_KEY,
            BERT_SPACE_TIMEOUT_SECONDS,
            BERT_SPACE_URL,
        )

        if BERT_SPACE_URL:
            # Legacy production path: BERT on a (paid, post-Caveat-62) Hugging
            # Face Space -- see backend/models/bert_remote.py. No torch or
            # transformers import happens on this path.
            from backend.models.bert_remote import BERTRemoteClassifier

            try:
                self.bert = BERTRemoteClassifier(
                    base_url=BERT_SPACE_URL,
                    api_key=BERT_SPACE_API_KEY,
                    timeout=BERT_SPACE_TIMEOUT_SECONDS,
                )
                logger.info("BERT configured as a remote proxy to %s", BERT_SPACE_URL)
            except ModelNotLoadedError as exc:
                self.load_errors["bert"] = str(exc)
                logger.warning("BERT remote proxy NOT configured: %s", exc)
            return

        if BERT_ONNX_REPO_ID:
            # Production path (Render), as of Caveat 62: a quantized ONNX
            # export served by onnxruntime + tokenizers -- no torch or
            # transformers import happens on this path either, and the model
            # itself is ~105MB instead of ~418MB, which is what actually fits
            # Render's free 512MB RAM in-process (no second host needed).
            # NOT imported from backend.training.export_onnx: that module
            # imports torch/transformers at module level (it is the training-
            # side tool), which would defeat the entire point of this path on
            # a torch-free host like Render. bert_onnx_classifier.MODEL_DIR is
            # the same path, defined independently so importing it never pulls
            # in torch.
            from backend.models.bert_onnx_classifier import MODEL_DIR as _LOCAL_ONNX_DIR
            from backend.models.bert_onnx_classifier import BERTOnnxClassifier

            try:
                self.bert = BERTOnnxClassifier(model_dir=_LOCAL_ONNX_DIR, repo_id=BERT_ONNX_REPO_ID)
                logger.info("BERT (ONNX, quantized) loaded from %s", self.bert.model_source)
            except ModelNotLoadedError as exc:
                self.load_errors["bert"] = str(exc)
                logger.warning("BERT (ONNX) NOT loaded: %s", exc)
            return

        # Local path (development, or any host that runs the full model
        # in-process): requires torch/transformers to actually be installed.
        try:
            from backend.models.bert_classifier import BERTClassifier
        except ImportError as exc:
            self.load_errors["bert"] = (
                f"torch/transformers are not installed, and BERT_SPACE_URL is "
                f"not set, so there is no way to serve BERT: {exc}"
            )
            logger.warning(
                "BERT NOT loaded (the API will serve TF-IDF and return 503 for "
                "BERT requests): %s",
                self.load_errors["bert"],
            )
            return

        try:
            self.bert = BERTClassifier()
            logger.info("Fine-tuned BERT loaded from %s", self.bert.model_source)
        except ModelNotLoadedError as exc:
            self.load_errors["bert"] = str(exc)
            logger.warning(
                "BERT NOT loaded (the API will serve TF-IDF and return 503 for "
                "BERT requests): %s",
                exc,
            )

    def get(self, name: str):
        """Return a loaded classifier by name, or raise ModelNotLoadedError.

        The routers call this instead of touching the attributes, so the
        "not loaded -> 503" decision is made in exactly one place.
        """
        classifier = getattr(self, name, None)
        if classifier is None:
            reason = self.load_errors.get(name, "model was never loaded")
            raise ModelNotLoadedError(f"Model '{name}' is not loaded yet: {reason}")
        return classifier

    def available(self) -> list[str]:
        """Names of the models that are ready to serve, in presentation order."""
        return [name for name in ("bert", "tfidf") if getattr(self, name) is not None]


#: The single instance the app uses. Populated by main.py's lifespan handler.
registry = ModelRegistry()
