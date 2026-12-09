import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import { getDatasetSummary } from "../services/api.js";

function Overview() {
  const navigate = useNavigate();
  const [dataset, setDataset] = useState(null);
  const [status, setStatus] = useState("loading");

  useEffect(() => {
    let active = true;
    getDatasetSummary()
      .then((summary) => {
        if (!active) return;
        setDataset(summary);
        setStatus("ready");
      })
      .catch(() => {
        if (active) setStatus("unavailable");
      });
    return () => {
      active = false;
    };
  }, []);

  const lutModel = dataset?.models?.lut_placed;
  const architectureSummary = Object.entries(dataset?.architecture_counts ?? {})
    .map(([name, count]) => `${name} (${count})`)
    .join(" · ");

  return (
    <div className="page overview-page">
      <section className="overview-hero research-hero" aria-labelledby="overview-title">
        <div className="overview-hero-copy">
          <p className="eyebrow">VLSI RESEARCH · VIVADO-GROUNDED</p>
          <h1 id="overview-title">Explore the design space before the next synthesis run.</h1>
          <p className="hero-subtitle">
            Predict placed LUT demand from measured multiplier implementations, then ask ZENTRA to explain what the result means.
          </p>
          <p className="hero-supporting-copy">
            Only source-verified Vivado records and observed architecture, adder, and width combinations are used. Unsupported timing and low-confidence power are not guessed.
          </p>
          <div className="hero-actions">
            <button type="button" className="primary-btn" onClick={() => navigate("/prediction")}>
              Explore predictions <span aria-hidden="true">→</span>
            </button>
            <button type="button" className="secondary-btn light" onClick={() => navigate("/report-analyzer")}>
              Analyze a report
            </button>
          </div>
        </div>

        <aside className="overview-research-evidence" aria-label="Live dataset evidence">
          <p className="eyebrow">DATASET READINESS</p>
          {status === "loading" ? (
            <p>Loading validated dataset status…</p>
          ) : status === "unavailable" ? (
            <p role="status">Backend is not connected. Dataset and model status are unavailable.</p>
          ) : (
            <>
              <div className="evidence-primary">
                <strong>{lutModel?.eligible_samples ?? 0}</strong>
                <span>source-verified LUT training records</span>
              </div>
              <dl className="evidence-list">
                <div>
                  <dt>Dataset records</dt>
                  <dd>{dataset.sample_count}</dd>
                </div>
                <div>
                  <dt>Trained target</dt>
                  <dd>{lutModel?.status === "trained" ? "Placed LUT" : "Unavailable"}</dd>
                </div>
              </dl>
              {architectureSummary && (
                <p className="evidence-caption">Observed designs: {architectureSummary}</p>
              )}
              {lutModel?.status !== "trained" && (
                <p className="evidence-caption">{lutModel?.reason ?? "No trained LUT model is currently available."}</p>
              )}
            </>
          )}
        </aside>
      </section>

      <section className="research-method" aria-labelledby="method-title">
        <p className="eyebrow">RESEARCH WORKFLOW</p>
        <h2 id="method-title">Reports → provenance checks → target-specific models → explained estimates</h2>
        <p>
          Vivado run metadata establishes the active design and operand width. Report values are retained with an audit trail, and a model is exposed only when its target has enough validated observations and held-out evaluation.
        </p>
      </section>
    </div>
  );
}

export default Overview;
