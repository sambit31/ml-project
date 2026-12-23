
const API_BASE =
  import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

// System 2: Search Google Fact Check and Google News.
export async function searchKeyword(keyword, token = null) {
  const headers = {
    "Content-Type": "application/json",
  };

  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE}/keyword-search`, {
    method: "POST",
    headers,
    body: JSON.stringify({ keyword }),
  });

  const data = await response.json();

  if (!response.ok) {
    throw new Error(
      data.detail || "Keyword search failed. Please try again."
    );
  }

  return data;
}

// System 2: Predict the relationship between a claim and evidence.
export async function predictEvidenceRelationship(claim, evidence) {
  const response = await fetch(`${API_BASE}/evidence-predict`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      claim,
      evidence,
    }),
  });

  const data = await response.json();

  if (!response.ok) {
    throw new Error(
      data.detail || data.error || "Evidence prediction failed."
    );
  }

  return data;
}
