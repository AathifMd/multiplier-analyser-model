import { useEffect, useState } from "react";

import { usePrediction } from "../context/usePrediction.js";
import { createPrediction, getPredictionStatus } from "../services/api.js";

function Prediction() {
  const { predictionState, setPredictionState } = usePrediction();
  const [status, setStatus] = useState(null);
  const [isLoadingStatus, setIsLoadingStatus] = useState(true);
  const [isPredicting, setIsPredicting] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  useEffect(() => {
    let active = true;
    getPredictionStatus()
      .then((response) => {
        if (!active) return;
        setStatus(response);
        const availableTarget = Object.entries(response.targets ?? {}).find(
          ([, target]) => target.status === "trained" && target.supported_inputs?.length
        );
        if (availableTarget) {
          const [targetName, target] = availableTarget;
          const firstInput = target.supported_inputs[0];
          setPredictionState((previous) => ({
            ...previous,
            target: targetName,
            architecture: firstInput.architecture,
            adderType: firstInput.adder_type,
            bitWidth: String(firstInput.bit_width),
            model: target.model,
          }));
        }
      })
      .catch((requestError) => {
        if (active) setError(requestError.message);
      })
      .finally(() => {
        if (active) setIsLoadingStatus(false);
      });
    return () => {
      active = false;
    };
  }, [setPredictionState]);

  const trainedTargets = Object.entries(status?.targets ?? {}).filter(
    ([, target]) => target.status === "trained" && target.supported_inputs?.length
  );
  const target = status?.targets?.[predictionState.target];
  const targetLabels = {
    lut_placed: "Placed LUTs",
    data_path_delay_ns: "Data path delay",
    total_power_w: "Total power",
  };
  const options = target?.supported_inputs ?? [];
  const architectures = [...new Set(options.map((item) => item.architecture))];
  const adders = [...new Set(
    options
      .filter((item) => item.architecture === predictionState.architecture)
      .map((item) => item.adder_type)
  )];
  const bitWidths = [...new Set(
    options
      .filter(
        (item) =>
          item.architecture === predictionState.architecture &&
          item.adder_type === predictionState.adderType
      )
      .map((item) => item.bit_width)
  )];
  const exactInputSupported = options.some(
    (item) =>
      item.architecture === predictionState.architecture &&
      item.adder_type === predictionState.adderType &&
      String(item.bit_width) === String(predictionState.bitWidth)
  );
  const unavailableTargets = Object.entries(status?.targets ?? {})
    .filter(([, item]) => item.status !== "trained" || !item.supported_inputs?.length)
    .map(([name, item]) => ({
      label: targetLabels[name] ?? name.replaceAll("_", " "),
      reason: item.reason,
    }));

  const updateInput = (field, value) => {
    setError("");
    setResult(null);
    setPredictionState((previous) => ({ ...previous, [field]: value, prediction: null }));
  };

  const generatePrediction = async () => {
    setError("");
    setIsPredicting(true);
    try {
      const response = await createPrediction({
        target: predictionState.target,
        architecture: predictionState.architecture,
        adder_type: predictionState.adderType,
        bit_width: Number(predictionState.bitWidth),
      });
      setResult(response);
      setPredictionState((previous) => ({
        ...previous,
        model: response.model,
        prediction: {
          value: response.prediction,
          lut: response.target.startsWith("lut_") ? response.prediction : null,
          delay: null,
          power: null,
          target: response.target,
          metrics: response.holdout_metrics,
        },
      }));
    } catch (requestError) {
      setError(requestError.message);
      setResult(null);
      setPredictionState((previous) => ({ ...previous, prediction: null }));
    } finally {
      setIsPredicting(false);
    }
  };

  return (
    <div className="page prediction-page">
      <header className="page-header prediction-header">
        <div>
          <p className="eyebrow">VIVADO-GROUNDED DESIGN EXPLORATION</p>
          <h1>Predict within the measured design space.</h1>
          <p className="page-description">
            ZENTRA estimates only targets supported by validated Vivado data, and explains the evidence behind each result.
          </p>
        </div>
      </header>

      {isLoadingStatus ? (
        <section className="prediction-unavailable" aria-live="polite">
          Loading trained model status…
        </section>
      ) : trainedTargets.length === 0 ? (
        <section className="prediction-unavailable" role="status">
          <h2>No trained prediction model is available.</h2>
          <p>{error || "A model will appear here only after the real Vivado dataset passes validation and meets training requirements."}</p>
        </section>
      ) : (
        <div className="prediction-layout">
          <aside className="card prediction-form-panel">
            <div className="panel-header">
              <p className="eyebrow">SCENARIO</p>
              <h2>Choose a measured configuration</h2>
              <p>Inputs are limited to combinations represented in the validated dataset.</p>
            </div>

            {unavailableTargets.length > 0 && (
              <div className="prediction-limits" role="status">
                <strong>Other targets are not currently available:</strong>
                <ul>
                  {unavailableTargets.map(({ label, reason }) => (
                    <li key={label}>{label}{reason ? ` — ${reason}` : ""}</li>
                  ))}
                </ul>
              </div>
            )}

            {trainedTargets.length > 1 && (
              <>
                <label htmlFor="prediction-target">Prediction target</label>
                <select
                  id="prediction-target"
                  value={predictionState.target}
                  onChange={(event) => {
                    const nextTargetName = event.target.value;
                    const nextTarget = status.targets[nextTargetName];
                    const firstInput = nextTarget.supported_inputs[0];
                    setError("");
                    setResult(null);
                    setPredictionState((previous) => ({
                      ...previous,
                      target: nextTargetName,
                      architecture: firstInput.architecture,
                      adderType: firstInput.adder_type,
                      bitWidth: String(firstInput.bit_width),
                      model: nextTarget.model,
                      prediction: null,
                    }));
                  }}
                >
                  {trainedTargets.map(([name]) => <option key={name} value={name}>{name.replaceAll("_", " ")}</option>)}
                </select>
              </>
            )}

            <label htmlFor="architecture">Multiplier architecture</label>
            <select
              id="architecture"
              value={predictionState.architecture}
              onChange={(event) => {
                const nextArchitecture = event.target.value;
                const firstAdder = options.find((item) => item.architecture === nextArchitecture);
                setError("");
                setResult(null);
                setPredictionState((previous) => ({
                  ...previous,
                  architecture: nextArchitecture,
                  adderType: firstAdder?.adder_type ?? "",
                  bitWidth: String(firstAdder?.bit_width ?? ""),
                  prediction: null,
                }));
              }}
            >
              {architectures.map((architecture) => <option key={architecture}>{architecture}</option>)}
            </select>

            <label htmlFor="adder-type">Adder implementation</label>
            <select
              id="adder-type"
              value={predictionState.adderType}
              onChange={(event) => {
                const nextAdder = event.target.value;
                const firstWidth = options.find(
                  (item) => item.architecture === predictionState.architecture && item.adder_type === nextAdder
                )?.bit_width;
                setError("");
                setResult(null);
                setPredictionState((previous) => ({
                  ...previous,
                  adderType: nextAdder,
                  bitWidth: String(firstWidth ?? ""),
                  prediction: null,
                }));
              }}
            >
              {adders.map((adder) => <option key={adder}>{adder}</option>)}
            </select>

            <label htmlFor="bit-width">Operand width</label>
            <select
              id="bit-width"
              value={predictionState.bitWidth}
              onChange={(event) => updateInput("bitWidth", event.target.value)}
            >
              {bitWidths.map((width) => <option key={width} value={width}>{width}-bit</option>)}
            </select>

            <button
              type="button"
              className="primary-btn"
              onClick={generatePrediction}
              disabled={isPredicting || !exactInputSupported}
            >
              {isPredicting ? "Running trained model…" : "Generate prediction"}
            </button>
            {error && <p className="prediction-error" role="alert">{error}</p>}
          </aside>

          <section className="card prediction-result-panel" aria-live="polite">
            <div className="panel-header">
              <p className="eyebrow">MODEL OUTPUT</p>
              <h2>{result ? `${targetLabels[result.target] ?? result.target} estimate` : "Prediction result"}</h2>
              <p>
                {result
                  ? `${result.inputs.architecture} architecture · ${result.inputs.adder_type} adder · ${result.inputs.bit_width}-bit`
                  : "Run a supported scenario to view a result grounded in the measured dataset."}
              </p>
            </div>
            {result ? (
              <>
                <div className="prediction-output">
                  <span>Estimated {targetLabels[result.target] ?? result.target}</span>
                  <strong>{result.prediction.toFixed(1)}</strong>
                  <small>
                    Grouped holdout MAE: {result.holdout_metrics.mae.toFixed(2)} {result.unit ?? ""}
                  </small>
                </div>
                <div className="prediction-evidence">
                  <p><strong>Model:</strong> {result.model.replaceAll("_", " ")}</p>
                  <p><strong>Training observations:</strong> {result.eligible_samples} eligible Vivado records</p>
                  <p><strong>Evaluation:</strong> {result.evaluation}</p>
                  <p>{result.caveat}</p>
                </div>
                
              </>
            ) : (
              <div className="empty-state">
                <p>Prediction appears here after a request to the trained backend model.</p>
                <p>No estimate is generated in the browser.</p>
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}

export default Prediction;
