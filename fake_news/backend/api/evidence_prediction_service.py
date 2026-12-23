from pathlib import Path
import joblib

BASE_DIR = Path(__file__).resolve().parent.parent

MODEL_PATH = (
    BASE_DIR
    / "ml"
    / "evidence_model"
    / "artifacts"
    / "evidence_classifier.joblib"
)

# Load the model once when the service is imported.
_bundle = None
_load_error = None

try:
    _bundle = joblib.load(MODEL_PATH)
except Exception as exc:
    _load_error = str(exc)


def predict_evidence_relationship(claim: str, evidence: str):
    """
    Predict the relationship between a claim and its evidence.

    Possible labels:
    SUPPORTS, REFUTES, NOT ENOUGH INFO
    """

    if _bundle is None:
        return {
            "status": "unavailable",
            "error": _load_error or "Evidence model could not be loaded.",
        }

    claim = claim.strip()
    evidence = evidence.strip()

    if not claim or not evidence:
        return {
            "status": "error",
            "error": "Both claim and evidence are required.",
        }

    # Keep input consistent with the training format.
    combined_text = (
        f"CLAIM: {claim} EVIDENCE: {evidence}"
    )

    try:
        vectorizer = _bundle["vectorizer"]
        model = _bundle["model"]

        features = vectorizer.transform([combined_text])
        prediction = model.predict(features)[0]

        return {
            "status": "success",
            "prediction": str(prediction),
            "model_name": _bundle.get("model_name", "Unknown"),
            "warning": (
                "Experimental prediction. This model has limited "
                "evaluation performance and must not be treated as "
                "independent proof of a claim."
            ),
        }

    except Exception as exc:
        return {
            "status": "error",
            "error": str(exc),
        }
