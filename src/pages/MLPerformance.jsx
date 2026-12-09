function MLPerformance() {

  const models = [
    {
      name: "Random Forest",
      r2: "0.94",
      mae: "12.4",
      rmse: "18.7",
    },
    {
      name: "Linear Regression",
      r2: "0.87",
      mae: "21.6",
      rmse: "29.3",
    },
  ];

  return (
    <div className="page">

      <div className="page-header">
        <div>
          <p className="eyebrow">MACHINE LEARNING</p>

          <h1>ML Performance</h1>

          <p className="page-description">
            Evaluate the performance of the trained prediction models.
          </p>
        </div>
      </div>

      <div className="model-grid">

        {models.map((model) => (
          <div className="model-card" key={model.name}>

            <div className="model-top">
              <div className="model-icon">AI</div>

              <div>
                <h2>{model.name}</h2>
                <span>Regression Model</span>
              </div>
            </div>

            <div className="model-metrics">

              <div>
                <span>R² Score</span>
                <strong>{model.r2}</strong>
              </div>

              <div>
                <span>MAE</span>
                <strong>{model.mae}</strong>
              </div>

              <div>
                <span>RMSE</span>
                <strong>{model.rmse}</strong>
              </div>

            </div>

          </div>
        ))}

      </div>

      <div className="card">

        <div className="section-heading">
          <div>
            <h2>Model Evaluation</h2>
            <p>Comparison of machine learning algorithms.</p>
          </div>
        </div>

        <table>

          <thead>
            <tr>
              <th>Model</th>
              <th>R² Score</th>
              <th>MAE</th>
              <th>RMSE</th>
              <th>Status</th>
            </tr>
          </thead>

          <tbody>

            {models.map((model, index) => (
              <tr key={model.name}>

                <td>{model.name}</td>

                <td>{model.r2}</td>

                <td>{model.mae}</td>

                <td>{model.rmse}</td>

                <td>
                  <span className="status-badge">
                    {index === 0 ? "Best Model" : "Evaluated"}
                  </span>
                </td>

              </tr>
            ))}

          </tbody>

        </table>

      </div>

      <div className="info-note">

        <strong>Evaluation Metrics</strong>

        <p>
          R² indicates how well the model explains the variation in
          the target metric. MAE and RMSE represent prediction error.
        </p>

      </div>

    </div>
  );
}

export default MLPerformance;