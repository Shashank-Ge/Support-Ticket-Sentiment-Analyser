"""HTTP proxy classifier that calls out to a Hugging Face Space for BERT
inference, instead of loading the model in this process.

Why this exists: Render's free web service tier is 512MB RAM / 0.1 CPU.
BERT-base's weights alone are ~440MB once loaded, which does not fit safely
alongside the rest of the FastAPI process. Moving BERT inference to a free
Hugging Face Space (2 vCPU / 16GB RAM, built for hosting models) and having
this backend call it over HTTP keeps Render's own process small -- see
hf_space/app.py for the Space side of this, and Challenges and Caveats/58
for the full reasoning (56 covers the earlier, narrower GitHub-file-size
problem this grew out of).

This class is deliberately interface-compatible with BERTClassifier (same
`.name`, `.predict`, `.predict_batch`, `.predict_proba`,
`.explain_attention`): the routers and backend/explain.py never need to know
which one they got, and no torch/transformers import happens anywhere in
this module, which is what lets Render's backend skip installing them.
"""

from __future__ import annotations

import httpx
import numpy as np

from backend.models.errors import InferenceError, InvalidInputError, ModelNotLoadedError


class BERTRemoteClassifier:
    """Proxies every call to a Space running hf_space/app.py."""

    name = "bert"

    def __init__(self, base_url: str, api_key: str = "", timeout: float = 60.0) -> None:
        if not base_url:
            raise ModelNotLoadedError(
                "BERT_SPACE_URL is empty; cannot construct a remote BERT proxy."
            )
        self.base_url = base_url.rstrip("/")
        self.model_source = f"huggingface_space:{self.base_url}"

        if not api_key:
            # Not fatal -- the Space may simply not have SPACE_API_KEY set
            # (e.g. while testing it directly) -- but worth a loud warning,
            # the same pattern as JWT_SECRET_IS_DEFAULT in backend/config.py.
            import logging

            logging.getLogger(__name__).warning(
                "BERT_SPACE_API_KEY is not set; requests to %s will go out "
                "with no X-API-Key header.",
                self.base_url,
            )

        headers = {"X-API-Key": api_key} if api_key else {}
        # One client reused for the process lifetime: httpx.Client pools
        # connections internally, avoiding a fresh TLS handshake on every
        # single prediction -- the same reason requests.Session exists.
        self._client = httpx.Client(base_url=self.base_url, headers=headers, timeout=timeout)

    def _post(self, path: str, json: dict) -> dict:
        try:
            response = self._client.post(path, json=json)
            response.raise_for_status()
        except httpx.TimeoutException as exc:
            # The Space's free tier sleeps after inactivity, like Render's
            # own free tier -- the first request after a quiet period can
            # take 20-60s to wake it, which this message explains rather
            # than presenting as an opaque failure.
            raise InferenceError(
                "The remote BERT service timed out -- it may be waking up "
                "from sleep after being idle. Please retry in a moment."
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise InferenceError(
                f"Remote BERT service returned {exc.response.status_code}: "
                f"{exc.response.text}"
            ) from exc
        except httpx.HTTPError as exc:
            raise InferenceError(f"Could not reach the remote BERT service: {exc}") from exc
        return response.json()

    def predict(self, text: str) -> dict:
        """Classify one string. See BERTClassifier.predict for the contract."""
        if text is None or not text.strip():
            raise InvalidInputError("Input text must not be empty.")
        return self.predict_batch([text])[0]

    def predict_batch(self, texts: list[str]) -> list[dict]:
        """Classify many strings in a single HTTP round trip.

        The Space batches these into one padded forward pass server-side
        (see hf_space/app.py's _predict_batch), so this stays one network
        call regardless of how many texts are sent -- important for LIME
        (below), which calls this with up to 200 perturbed variants at once.
        """
        if not texts:
            return []
        for text in texts:
            if text is None or not text.strip():
                raise InvalidInputError("Input texts must not be empty.")
        return self._post("/predict", {"texts": texts})["results"]

    def predict_proba(self, texts: list[str]) -> np.ndarray:
        """Full class-probability matrix, ordered [P(Negative), P(Positive)].

        Stretch goal S2 (LIME): backend/explain.py calls this identically
        whether it got a BERTClassifier, a BERTRemoteClassifier, or a
        TFIDFClassifier.
        """
        if not texts:
            return np.empty((0, 2))
        data = self._post("/predict_proba", {"texts": list(texts)})
        return np.array(data["probabilities"])

    def explain_attention(self, text: str) -> dict:
        """Stretch goal S1. See BERTClassifier.explain_attention for the contract."""
        if text is None or not text.strip():
            raise InvalidInputError("Input text must not be empty.")
        return self._post("/explain_attention", {"text": text})
