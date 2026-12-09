function Dataset() {

  const data = [
    {
      architecture: "Array",
      bits: 8,
      lut: 420,
      delay: 8.42,
      power: 0.82,
    },
    {
      architecture: "Braun",
      bits: 8,
      lut: 380,
      delay: 7.95,
      power: 0.76,
    },
    {
      architecture: "Wallace Tree",
      bits: 8,
      lut: 315,
      delay: 5.84,
      power: 0.68,
    },
    {
      architecture: "Dadda",
      bits: 8,
      lut: 290,
      delay: 5.52,
      power: 0.64,
    },
    {
      architecture: "Booth Radix-4",
      bits: 8,
      lut: 265,
      delay: 4.91,
      power: 0.59,
    },
    {
      architecture: "Vedic",
      bits: 8,
      lut: 340,
      delay: 6.32,
      power: 0.71,
    },
  ];

  return (
    <div className="page">

      <div className="page-header">

        <div>
          <p className="eyebrow">DATA MANAGEMENT</p>

          <h1>Dataset & Analysis</h1>

          <p className="page-description">
            Explore the synthesis dataset used for machine learning.
          </p>
        </div>

        <button className="secondary-btn">
          Export Dataset
        </button>

      </div>

      <div className="stats-grid">

        <div className="stat-card">
          <span>Total Records</span>
          <strong>{data.length}</strong>
          <small>Current sample dataset</small>
        </div>

        <div className="stat-card">
          <span>Features</span>
          <strong>5</strong>
          <small>Input and target features</small>
        </div>

        <div className="stat-card">
          <span>Architectures</span>
          <strong>6</strong>
          <small>Multiplier designs</small>
        </div>

        <div className="stat-card">
          <span>Target Metrics</span>
          <strong>3</strong>
          <small>LUT • Delay • Power</small>
        </div>

      </div>

      <div className="card">

        <div className="section-heading">

          <div>
            <h2>Synthesis Dataset</h2>

            <p>
              Sample records collected from synthesis reports.
            </p>
          </div>

        </div>

        <div className="table-wrapper">

          <table>

            <thead>
              <tr>
                <th>Architecture</th>
                <th>Bit Width</th>
                <th>LUT</th>
                <th>Delay (ns)</th>
                <th>Power (W)</th>
              </tr>
            </thead>

            <tbody>

              {data.map((row) => (
                <tr key={row.architecture}>

                  <td>{row.architecture}</td>

                  <td>{row.bits}-bit</td>

                  <td>{row.lut}</td>

                  <td>{row.delay}</td>

                  <td>{row.power}</td>

                </tr>
              ))}

            </tbody>

          </table>

        </div>

      </div>

      <div className="pipeline-card">

        <h2>Data Processing Pipeline</h2>

        <div className="pipeline">

          <span>Vivado Report</span>
          <b>→</b>
          <span>Data Extraction</span>
          <b>→</b>
          <span>Preprocessing</span>
          <b>→</b>
          <span>ML Dataset</span>

        </div>

      </div>

    </div>
  );
}

export default Dataset;