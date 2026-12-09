import { useState } from "react";

function Comparision() {

  const [metric, setMetric] = useState("lut");

  const architectures = [
    {
      name: "Array",
      lut: 420,
      delay: 8.42,
      power: 0.82,
    },
    {
      name: "Braun",
      lut: 380,
      delay: 7.95,
      power: 0.76,
    },
    {
      name: "Wallace Tree",
      lut: 315,
      delay: 5.84,
      power: 0.68,
    },
    {
      name: "Dadda",
      lut: 290,
      delay: 5.52,
      power: 0.64,
    },
    {
      name: "Booth Radix-4",
      lut: 265,
      delay: 4.91,
      power: 0.59,
    },
    {
      name: "Vedic",
      lut: 340,
      delay: 6.32,
      power: 0.71,
    },
  ];

  const metricInfo = {
    lut: {
      label: "LUT",
      unit: "LUTs",
    },
    delay: {
      label: "Delay",
      unit: "ns",
    },
    power: {
      label: "Power",
      unit: "W",
    },
  };

  const best = [...architectures].sort(
    (a, b) => a[metric] - b[metric]
  )[0];

  const maxValue = Math.max(
    ...architectures.map((item) => item[metric])
  );

  return (
    <div className="page">

      <div className="page-header">
        <div>
          <p className="eyebrow">ARCHITECTURE ANALYSIS</p>

          <h1>Architecture Comparison</h1>

          <p className="page-description">
            Compare multiplier architectures across synthesis metrics.
          </p>
        </div>
      </div>

      <div className="metric-tabs">

        <button
          className={metric === "lut" ? "tab active" : "tab"}
          onClick={() => setMetric("lut")}
        >
          LUT
        </button>

        <button
          className={metric === "delay" ? "tab active" : "tab"}
          onClick={() => setMetric("delay")}
        >
          Delay
        </button>

        <button
          className={metric === "power" ? "tab active" : "tab"}
          onClick={() => setMetric("power")}
        >
          Power
        </button>

      </div>

      <div className="best-banner">

        <div className="trophy">★</div>

        <div>
          <span>BEST {metricInfo[metric].label}</span>
          <h2>{best.name}</h2>
        </div>

        <strong>
          {best[metric]} {metricInfo[metric].unit}
        </strong>

      </div>

      <div className="card">

        <div className="section-heading">
          <div>
            <h2>Metric Comparison</h2>
            <p>Lower value indicates better efficiency.</p>
          </div>
        </div>

        <div className="comparison-list">

          {architectures.map((item) => {

            const width =
              (item[metric] / maxValue) * 100;

            return (
              <div className="comparison-row" key={item.name}>

                <div className="comparison-name">
                  {item.name}
                </div>

                <div className="bar-track">
                  <div
                    className="bar"
                    style={{ width: `${width}%` }}
                  ></div>
                </div>

                <div className="comparison-value">
                  {item[metric]} {metricInfo[metric].unit}
                </div>

              </div>
            );
          })}

        </div>

      </div>

      <div className="card table-card">

        <h2>Detailed Comparison</h2>

        <table>

          <thead>
            <tr>
              <th>Architecture</th>
              <th>LUT</th>
              <th>Delay</th>
              <th>Power</th>
            </tr>
          </thead>

          <tbody>

            {architectures.map((item) => (
              <tr key={item.name}>
                <td>{item.name}</td>
                <td>{item.lut}</td>
                <td>{item.delay} ns</td>
                <td>{item.power} W</td>
              </tr>
            ))}

          </tbody>

        </table>

      </div>

    </div>
  );
}

export default Comparision;