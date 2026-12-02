"""Shared, single-source metrics for the pptx deck and the Artifact deck.

Re-generate both (build_pptx.py's output and the Artifact) from this one file
after the full BERT retrain finishes and the numbers change.
"""

METRICS = {
    "rows": [
        ["Accuracy", "81.65%", "91.63%", "+9.98%"],
        ["F1 Score", "82.57%", "91.81%", "+9.24%"],
        ["Precision", "79.96%", "91.50%", "+11.54%"],
        ["Recall", "85.36%", "92.12%", "+6.76%"],
    ],
    "acc_gain": "9.98",
    "f1_gain": "9.24",
}
