const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "/api";

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, options);
  } catch {
    throw new Error("ZENTRA API is unavailable. Start the backend and try again.");
  }
  let payload;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  if (!response.ok) {
    const detail = payload?.detail;
    throw new Error(typeof detail === "string" ? detail : `Request failed (${response.status}).`);
  }
  return payload;
}

export function getPredictionStatus() {
  return request("/predictions/status");
}

export function createPrediction(inputs) {
  return request("/predictions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(inputs),
  });
}

export function getDatasetSummary() {
  return request("/dataset/summary");
}

export function getReportSummary() {
  return request("/reports/summary");
}

export function analyzeReport(file) {
  const data = new FormData();
  data.append("file", file);
  return request("/reports/analyze", { method: "POST", body: data });
}

export function rebuildDataset() {
  return request("/dataset/build", { method: "POST" });
}
