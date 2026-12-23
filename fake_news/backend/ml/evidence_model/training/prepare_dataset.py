import csv
from collections import Counter
from pathlib import Path

from datasets import load_dataset

# Locate the evidence model dataset folder
BASE_DIR = Path(__file__).resolve().parents[1]
OUTPUT_DIR = BASE_DIR / "dataset" / "processed"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

EXPECTED_LABELS = {
    "SUPPORTS",
    "REFUTES",
    "NOT ENOUGH INFO",
}

print("Loading VitaminC dataset...")
dataset = load_dataset("tals/vitaminc")

for split_name in ["train", "validation", "test"]:

    split = dataset[split_name]
    output_file = OUTPUT_DIR / f"{split_name}.csv"

    label_counts = Counter()
    total_records = 0

    print(f"\nPreparing {split_name} split...")

    with open(output_file, "w", encoding="utf-8", newline="") as file:

        writer = csv.DictWriter(
            file,
            fieldnames=["claim", "evidence", "label"]
        )

        writer.writeheader()

        for item in split:

            claim = item["claim"]
            evidence = item["evidence"]
            label = item["label"]

            if not claim or not evidence:
                continue

            if label not in EXPECTED_LABELS:
                raise ValueError(f"Unexpected label: {label}")

            writer.writerow({
                "claim": claim.strip(),
                "evidence": evidence.strip(),
                "label": label,
            })

            label_counts[label] += 1
            total_records += 1

    print("Saved:", output_file)
    print("Records:", total_records)
    print("Label distribution:", dict(label_counts))

print("\nDataset preparation completed successfully!")
print("Output directory:", OUTPUT_DIR)
