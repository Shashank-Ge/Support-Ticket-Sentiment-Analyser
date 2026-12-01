"""Push the quantized ONNX BERT export to a Hugging Face Hub model repo.

Same "too big for git" pattern as backend/training/push_to_hub.py (Caveat
56): the quantized model (~105MB) is still over GitHub's 100MB per-file
limit. Hugging Face Hub has no such limit and is free for a public repo.

Run once, after backend/training/export_onnx.py:
    python -m backend.training.push_onnx_to_hub yourname/support-ticket-bert-onnx

Prerequisites: same as push_to_hub.py -- `huggingface-cli login` (or
HF_TOKEN in the environment) already set up; this script never asks for a
token itself.

After pushing, set BERT_ONNX_REPO_ID=yourname/support-ticket-bert-onnx in the
deployed backend's environment -- bert_onnx_classifier.py then downloads from
the Hub automatically instead of expecting a local saved_models/bert_onnx/
directory. See Challenges and Caveats/62.
"""

from __future__ import annotations

import sys

from huggingface_hub import HfApi

from backend.models.bert_onnx_classifier import MODEL_DIR as OUTPUT_DIR


def main() -> None:
    if len(sys.argv) != 2:
        print(__doc__)
        print("\nUsage: python -m backend.training.push_onnx_to_hub <your-hf-username>/<repo-name>")
        sys.exit(1)

    repo_id = sys.argv[1]

    if not OUTPUT_DIR.is_dir() or not (OUTPUT_DIR / "model.quant.onnx").exists():
        print(f"No ONNX export found at {OUTPUT_DIR}. Run `python -m backend.training.export_onnx` first.")
        sys.exit(1)

    api = HfApi()
    print(f"Creating (or reusing) model repo: {repo_id}")
    api.create_repo(repo_id, repo_type="model", exist_ok=True)

    print(f"Uploading {OUTPUT_DIR} -> {repo_id} ...")
    api.upload_folder(folder_path=str(OUTPUT_DIR), repo_id=repo_id, repo_type="model")

    print(f"\nDone. ONNX model is live at https://huggingface.co/{repo_id}")
    print(f"Set BERT_ONNX_REPO_ID={repo_id} in the deployed backend's environment.")


if __name__ == "__main__":
    main()
