"""Create (or update) the Hugging Face Space that serves BERT inference, and
upload this directory's contents to it.

Run once, after the model itself has been pushed with
backend/training/push_to_hub.py, and again any time app.py or the
Dockerfile here change:

    python -m hf_space.deploy_space yourname/support-ticket-bert-space

Prerequisites: `huggingface-cli login` (or `hf auth login`) must already have
been run interactively in this same environment -- the same convention as
push_to_hub.py, so a credential only ever passes through the official CLI's
own login prompt, never through this script or through chat.

After this succeeds, two things still need setting by hand (not automatable
from here -- they are secrets, and belong in each platform's own dashboard,
never in a script or a repo):

1. In the Space's own Settings -> Variables and secrets:
     BERT_HF_REPO_ID = the model repo id from push_to_hub.py
     SPACE_API_KEY   = a random shared secret
                       (python -c "import secrets; print(secrets.token_urlsafe(32))")
2. In Render's dashboard, set:
     BERT_SPACE_URL     = https://<you>-<space-name>.hf.space
     BERT_SPACE_API_KEY = the same value as SPACE_API_KEY above
"""

from __future__ import annotations

import sys
from pathlib import Path

from huggingface_hub import HfApi

_SPACE_DIR = Path(__file__).resolve().parent
# Never re-upload the deploy tooling itself -- it is not part of the Space's
# runtime image, only of this repo.
_IGNORE_PATTERNS = ["deploy_space.py", "__pycache__", "*.pyc"]


def main() -> None:
    if len(sys.argv) != 2:
        print(__doc__)
        print("\nUsage: python -m hf_space.deploy_space <your-hf-username>/<space-name>")
        sys.exit(1)

    repo_id = sys.argv[1]
    api = HfApi()

    print(f"Creating (or reusing) Space: {repo_id}")
    api.create_repo(repo_id, repo_type="space", space_sdk="docker", exist_ok=True)

    print(f"Uploading {_SPACE_DIR} -> {repo_id} ...")
    api.upload_folder(
        folder_path=str(_SPACE_DIR),
        repo_id=repo_id,
        repo_type="space",
        ignore_patterns=_IGNORE_PATTERNS,
    )

    print(f"\nDone. Space is live at https://huggingface.co/spaces/{repo_id}")
    print(
        "Now set BERT_HF_REPO_ID and SPACE_API_KEY in the Space's Settings -> "
        "Variables and secrets, and BERT_SPACE_URL / BERT_SPACE_API_KEY in "
        "Render's dashboard once the Space finishes building."
    )


if __name__ == "__main__":
    main()
