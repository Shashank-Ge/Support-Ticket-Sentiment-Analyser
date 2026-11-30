"""Push the fine-tuned BERT weights to a Hugging Face Hub model repo.

Why this exists: the trained model is ~418MB (model.safetensors), over
GitHub's 100MB per-file limit, so it cannot simply be committed alongside the
rest of this project's source for a host like Render to pull. Hugging Face
Hub is built for exactly this -- hosting model weights -- and it is free for
a public model repo.

Run once, after training and before deploying:
    python -m backend.training.push_to_hub yourname/support-ticket-bert-sst2

Prerequisites: `huggingface-cli login` (or `hf auth login`) must already have
been run interactively in this same environment -- this script deliberately
takes no token argument and never asks for one, so a credential never has to
pass through anything other than the official CLI's own login prompt. See
Challenges and Caveats/56.

After pushing, set BERT_HF_REPO_ID=yourname/support-ticket-bert-sst2 in the
deployed backend's environment (see backend/.env.example) -- bert_classifier.py
then downloads from the Hub automatically instead of expecting a local
saved_models/bert/ directory.
"""

from __future__ import annotations

import sys

from huggingface_hub import HfApi

from backend.models.bert_classifier import MODEL_DIR


def main() -> None:
    if len(sys.argv) != 2:
        print(__doc__)
        print("\nUsage: python -m backend.training.push_to_hub <your-hf-username>/<repo-name>")
        sys.exit(1)

    repo_id = sys.argv[1]

    if not MODEL_DIR.is_dir() or not (MODEL_DIR / "config.json").exists():
        print(
            f"No fine-tuned model found at {MODEL_DIR}. Run "
            "`python -m backend.training.train_bert` first."
        )
        sys.exit(1)

    api = HfApi()
    print(f"Creating (or reusing) model repo: {repo_id}")
    api.create_repo(repo_id, repo_type="model", exist_ok=True)

    print(f"Uploading {MODEL_DIR} -> {repo_id} ...")
    api.upload_folder(
        folder_path=str(MODEL_DIR),
        repo_id=repo_id,
        repo_type="model",
        # training_log.json is build-time provenance, not a model artifact a
        # downstream `from_pretrained` call needs -- excluded to keep the repo
        # to exactly what inference requires.
        ignore_patterns=["training_log.json"],
    )

    print(f"\nDone. Model is live at https://huggingface.co/{repo_id}")
    print(f"Set BERT_HF_REPO_ID={repo_id} in the deployed backend's environment.")


if __name__ == "__main__":
    main()
