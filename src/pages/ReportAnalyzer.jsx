import { useRef, useState } from "react";

import { usePrediction } from "../context/usePrediction.js";
import { analyzeReport as analyzeUploadedReport } from "../services/api.js";
import { rebuildValidatedDataset } from "../services/datasetService.js";

const resourceDefinitions = [
  { key: "lut", label: "LUT", description: "Look-up tables used", chartLabel: "LUT" },
  { key: "registers", label: "Registers", description: "Sequential elements", chartLabel: "Registers" },
  { key: "dsp", label: "DSP", description: "DSP blocks used", chartLabel: "DSP" },
  { key: "bram", label: "BRAM", description: "Block RAM used", chartLabel: "BRAM" },
];

const timingDefinitions = [
  { key: "clockPeriod", label: "Clock Period", unit: "ns" },
  { key: "delay", label: "Data Path Delay", unit: "ns" },
  { key: "setupSlack", label: "Setup Slack", unit: "ns" },
  { key: "holdSlack", label: "Hold Slack", unit: "ns" },
  { key: "maxFrequency", label: "Maximum Frequency" },
];

const powerDefinitions = [
  { key: "total", label: "Total Power" },
  { key: "dynamic", label: "Dynamic Power" },
  { key: "static", label: "Static Power" },
];

function formatFileSize(bytes) {
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function buildAnalysisSummary(report) {
  const statements = [];
  if (report.resources.lut.value !== null) {
    statements.push(`The report contains ${report.resources.lut.value} LUTs.`);
  }
  if (report.timing.delay !== null) {
    statements.push(`The reported data path delay is ${report.timing.delay} ns.`);
  }
  if (report.timing.setupSlack !== null) {
    statements.push(`The reported setup slack is ${report.timing.setupSlack} ns.`);
  }
  if (report.power.total !== null) {
    statements.push(`The reported total power is ${report.power.total}.`);
  }

  return statements.length > 0
    ? statements.join(" ")
    : "Not enough report data is available to generate a detailed analysis.";
}

function ReportAnalyzer() {
  const { setReportContext, explainReport } = usePrediction();
  const fileInputRef = useRef(null);
  const [selectedFile, setSelectedFile] = useState(null);
  const [report, setReport] = useState(null);
  const [isDragging, setIsDragging] = useState(false);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");
  const [datasetMessage, setDatasetMessage] = useState("");
  const [isBuildingDataset, setIsBuildingDataset] = useState(false);

  const selectFile = (file) => {
    setErrorMessage("");
    setDatasetMessage("");
    setReport(null);
    setReportContext(null);

    if (!file) {
      setSelectedFile(null);
      return;
    }
    if (!file.name.toLowerCase().endsWith(".rpt")) {
      setSelectedFile(null);
      setErrorMessage("Please select a Vivado report with the .rpt extension.");
      return;
    }
    if (file.size === 0) {
      setSelectedFile(null);
      setErrorMessage("The selected report is empty.");
      return;
    }
    if (file.size > 20 * 1024 * 1024) {
      setSelectedFile(null);
      setErrorMessage("The selected report exceeds the 20 MiB upload limit.");
      return;
    }

    setSelectedFile(file);
  };

  const handleFileInput = (event) => {
    selectFile(event.target.files?.[0] ?? null);
    event.target.value = "";
  };

  const handleDrop = (event) => {
    event.preventDefault();
    setIsDragging(false);
    selectFile(event.dataTransfer.files?.[0] ?? null);
  };

  const analyzeReport = async () => {
    if (!selectedFile) {
      setErrorMessage("Please upload a .rpt file.");
      return;
    }

    setIsAnalyzing(true);
    setErrorMessage("");
    setDatasetMessage("");
    try {
      const parsedReport = await analyzeUploadedReport(selectedFile);
      setReport(parsedReport);
      setReportContext(parsedReport);
    } catch (error) {
      setReport(null);
      setReportContext(null);
      setErrorMessage(
        error instanceof Error
          ? error.message
          : "Unable to read this report. Check that it is a supported Vivado .rpt file."
      );
    } finally {
      setIsAnalyzing(false);
    }
  };

  const removeFile = () => {
    setSelectedFile(null);
    setReport(null);
    setReportContext(null);
    setErrorMessage("");
    setDatasetMessage("");
  };

  const analyzeAnotherReport = () => {
    removeFile();
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const handleRebuildDataset = async () => {
    setIsBuildingDataset(true);
    setDatasetMessage("");
    try {
      const response = await rebuildValidatedDataset();
      setDatasetMessage(
        `Dataset rebuilt from ${response.parse_summary.consolidated_record_count} configured Vivado run/design records. This uploaded file was analyzed in memory and was not added because it has no trusted run metadata.`
      );
    } catch (error) {
      setDatasetMessage(
        error instanceof Error
          ? error.message
          : "Dataset rebuild failed."
      );
    } finally {
      setIsBuildingDataset(false);
    }
  };

  const timingAvailable = report && report.availability.hasTiming;
  const powerAvailable = report && report.availability.hasPower;
  const resourceChartMetrics = report
    ? resourceDefinitions
      .map((definition) => ({
        ...definition,
        value: report.resources[definition.key].value,
        utilization: report.resources[definition.key].utilization,
      }))
      .filter((metric) => metric.utilization !== null)
    : [];

  return (
    <div className="page report-page">
      <header className="page-header">
        <p className="eyebrow">VIVADO REPORT ANALYSIS</p>
        <h1>Report Analyzer</h1>
        <p className="page-description">
          Analyze Vivado synthesis reports and extract key hardware metrics for ZENTRA.
        </p>
      </header>

      <section className="report-panel upload-panel" aria-labelledby="upload-title">
        <div className="report-section-heading">
          <div>
            <h2 id="upload-title">Upload Vivado Report</h2>
            <p>Upload a .rpt file generated by Xilinx Vivado to extract synthesis and implementation metrics.</p>
          </div>
          <span className="report-format-badge">.RPT FILE</span>
        </div>

        <div
          className={`report-dropzone${isDragging ? " is-dragging" : ""}${selectedFile ? " has-file" : ""}`}
          onDragOver={(event) => {
            event.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={(event) => {
            if (!event.currentTarget.contains(event.relatedTarget)) {
              setIsDragging(false);
            }
          }}
          onDrop={handleDrop}
        >
          {selectedFile ? (
            <div className="selected-report">
              <span className="report-file-icon" aria-hidden="true">RPT</span>
              <div className="selected-report-details">
                <strong>{selectedFile.name}</strong>
                <span>{formatFileSize(selectedFile.size)}</span>
              </div>
              <button type="button" className="text-action" onClick={removeFile}>
                Remove
              </button>
            </div>
          ) : (
            <div className="upload-prompt">
              <span className="upload-icon" aria-hidden="true">↑</span>
              <h3>Drag &amp; drop your Vivado report</h3>
              <p>or choose a report file from your device</p>
              <button
                type="button"
                className="secondary-btn light"
                onClick={() => fileInputRef.current?.click()}
              >
                Choose .rpt File
              </button>
              <small>Supported format: .rpt</small>
            </div>
          )}
        </div>

        <input
          ref={fileInputRef}
          className="report-file-input"
          type="file"
          accept=".rpt"
          onChange={handleFileInput}
          aria-label="Choose Vivado report file"
        />

        {errorMessage && <p className="report-alert error" role="alert">{errorMessage}</p>}

        <div className="upload-actions">
          
          <button
            type="button"
            className="primary-btn"
            onClick={analyzeReport}
            disabled={!selectedFile || isAnalyzing}
          >
            {isAnalyzing ? "Analyzing Report…" : "Analyze Report"}
          </button>
        </div>
      </section>

      {report && (
        <div className="report-results" aria-live="polite">
          <section className="report-panel" aria-labelledby="report-info-title">
            <div className="report-section-heading">
              <div>
                <p className="eyebrow">ANALYSIS RESULT</p>
                <h2 id="report-info-title">Report Information</h2>
              </div>
              <span className="analysis-status"><span aria-hidden="true">✓</span> Successfully analyzed</span>
            </div>

            <dl className="report-info-grid">
              <div><dt>File Name</dt><dd>{report.fileName}</dd></div>
              <div><dt>Report Type</dt><dd>{report.reportType}</dd></div>
              <div><dt>Architecture</dt><dd>{report.architecture ?? "N/A"}</dd></div>
              <div><dt>Bit Width</dt><dd>{report.bitWidth ?? "N/A"}</dd></div>
              <div><dt>FPGA Device</dt><dd>{report.device ?? "Not available in report"}</dd></div>
              <div><dt>Analysis Status</dt><dd>Successfully analyzed</dd></div>
            </dl>
            {report.warnings?.length > 0 && (
              <ul className="report-inline-note" aria-label="Report parsing notes">
                {report.warnings.map((warning) => <li key={warning}>{warning}</li>)}
              </ul>
            )}
          </section>

          <section className="report-content-section" aria-labelledby="resource-title">
            <div className="report-section-heading">
              <div>
                <p className="eyebrow">IMPLEMENTATION RESOURCES</p>
                <h2 id="resource-title">Resource Utilization</h2>
              </div>
            </div>

            <div className="report-resource-grid">
              {resourceDefinitions.map((metric) => {
                const extracted = report.resources[metric.key];
                return (
                  <article className="report-metric-card" key={metric.key}>
                    <span className="report-metric-name">{metric.label}</span>
                    <strong>{extracted.value ?? "N/A"}</strong>
                    <span className="report-metric-description">{metric.description}</span>
                    {extracted.utilization !== null && (
                      <span className="report-utilization">{extracted.utilization}% utilization</span>
                    )}
                  </article>
                );
              })}
            </div>
            {!report.availability.hasResources && (
              <p className="report-inline-note">Resource utilization metrics were not found in this report.</p>
            )}
          </section>

          <div className="report-analysis-grid">
            <section className="report-panel" aria-labelledby="timing-title">
              <div className="report-section-heading">
                <div>
                  <p className="eyebrow">CONSTRAINTS &amp; PATHS</p>
                  <h2 id="timing-title">Timing Analysis</h2>
                </div>
              </div>

              {timingAvailable ? (
                <>
                  <dl className="report-value-list">
                    {timingDefinitions.map((metric) => (
                      <div key={metric.key}>
                        <dt>{metric.label}</dt>
                        <dd>
                          {report.timing[metric.key] !== null
                            ? metric.unit
                              ? `${report.timing[metric.key]} ${metric.unit}`
                              : report.timing[metric.key]
                            : "N/A"}
                        </dd>
                      </div>
                    ))}
                  </dl>
                  {report.timing.setupSlack !== null && (
                    <p className="report-inline-note">
                      Setup slack is the timing margin against the report constraints.
                    </p>
                  )}
                </>
              ) : (
                <p className="report-empty-inline">Timing information not available in this report.</p>
              )}
            </section>

            <section className="report-panel" aria-labelledby="power-title">
              <div className="report-section-heading">
                <div>
                  <p className="eyebrow">POWER ESTIMATES</p>
                  <h2 id="power-title">Power Analysis</h2>
                </div>
              </div>

              {powerAvailable ? (
                <dl className="report-value-list">
                  {powerDefinitions.map((metric) => (
                    <div key={metric.key}>
                      <dt>{metric.label}</dt>
                      <dd>
                        {report.power[metric.key] !== null
                          ? report.power[metric.key]
                          : "N/A"}
                      </dd>
                    </div>
                  ))}
                </dl>
              ) : (
                <p className="report-empty-inline">Power data is not available in this report.</p>
              )}
            </section>
          </div>

          <section className="report-panel" aria-labelledby="visual-summary-title">
            <div className="report-section-heading">
              <div>
                <p className="eyebrow">EXTRACTED VALUES ONLY</p>
                <h2 id="visual-summary-title">Visual Summary</h2>
              </div>
            </div>

            {resourceChartMetrics.length > 0 ? (
              <div className="report-chart" role="img" aria-label="Reported resource utilization percentages">
                {resourceChartMetrics.map((metric) => (
                  <div className="report-chart-row" key={metric.key}>
                    <span>{metric.chartLabel}</span>
                    <div className="report-chart-track">
                      <div
                        className="report-chart-fill"
                        style={{ width: `${Math.min(Number(metric.utilization), 100)}%` }}
                      />
                    </div>
                    <strong>{metric.utilization}%</strong>
                  </div>
                ))}
              </div>
            ) : (
              <p className="report-empty-inline">
                Utilization percentages were not found. Upload and analyze a Vivado report with utilization data to visualize metrics.
              </p>
            )}
          </section>

          <section className="report-panel analysis-summary-panel" aria-labelledby="zentra-analysis-title">
            <div className="report-section-heading">
              <div>
                <p className="eyebrow">REPORT INTERPRETATION</p>
                <h2 id="zentra-analysis-title">ZENTRA Analysis</h2>
              </div>
            </div>
            <p>{buildAnalysisSummary(report)}</p>
          </section>

          <section className="dataset-action-panel" aria-labelledby="dataset-action-title">
            <div className="dataset-action-copy">
              <span className="dataset-action-icon" aria-hidden="true">↳</span>
              <div>
                <h2 id="dataset-action-title">Curated Dataset</h2>
                <p>
                  Rebuild the curated dataset from configured Vivado runs. This upload is analyzed in memory and is not automatically treated as a trusted training record.
                </p>
              </div>
            </div>
            <button type="button" className="primary-btn" onClick={handleRebuildDataset} disabled={isBuildingDataset}>
              {isBuildingDataset ? "Rebuilding dataset…" : "Rebuild validated dataset"}
            </button>
          </section>
          {datasetMessage && <p className="report-alert dataset-notice" role="status">{datasetMessage}</p>}

          <div className="report-actions">
            <button type="button" className="secondary-btn light" onClick={analyzeAnotherReport}>
              Analyze Another Report
            </button>
            <button type="button" className="secondary-btn light" onClick={() => explainReport(report)}>
              Explain with ZENTRA Assistant
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export default ReportAnalyzer;
