import { useState } from "react";

function Recommendation() {

  const [goal, setGoal] = useState("balanced");
  const [recommendation, setRecommendation] = useState(null);

  const recommendations = {
    power: {
      name: "Booth Radix-4",
      reason: "Lowest estimated power consumption.",
      value: "0.59 W",
    },

    delay: {
      name: "Booth Radix-4",
      reason: "Lowest estimated propagation delay.",
      value: "4.91 ns",
    },

    lut: {
      name: "Booth Radix-4",
      reason: "Lowest estimated LUT utilization.",
      value: "265 LUTs",
    },

    balanced: {
      name: "Booth Radix-4",
      reason: "Best overall balance across LUT, delay and power.",
      value: "Balanced",
    },
  };

  const generateRecommendation = () => {
    setRecommendation(recommendations[goal]);
  };

  return (
    <div className="page">

      <div className="page-header">
        <div>
          <p className="eyebrow">DESIGN ASSISTANT</p>

          <h1>Architecture Recommendation</h1>

          <p className="page-description">
            Select your optimization goal and let ZENTRA recommend
            an architecture.
          </p>
        </div>
      </div>

      <div className="recommendation-layout">

        <div className="card">

          <h2>Optimization Goal</h2>

          <p className="card-description">
            What is most important for your design?
          </p>

          <div className="goal-options">

            <button
              className={goal === "power" ? "goal active" : "goal"}
              onClick={() => setGoal("power")}
            >
              <strong>Low Power</strong>
              <span>Minimize power consumption</span>
            </button>

            <button
              className={goal === "delay" ? "goal active" : "goal"}
              onClick={() => setGoal("delay")}
            >
              <strong>Low Delay</strong>
              <span>Maximize speed</span>
            </button>

            <button
              className={goal === "lut" ? "goal active" : "goal"}
              onClick={() => setGoal("lut")}
            >
              <strong>Low LUT</strong>
              <span>Reduce hardware resources</span>
            </button>

            <button
              className={
                goal === "balanced"
                  ? "goal active"
                  : "goal"
              }
              onClick={() => setGoal("balanced")}
            >
              <strong>Balanced</strong>
              <span>Balance all metrics</span>
            </button>

          </div>

          <button
            className="primary-btn"
            onClick={generateRecommendation}
          >
            Generate Recommendation
          </button>

        </div>

        <div className="recommendation-result">

          {!recommendation ? (

            <div className="recommendation-empty">
              <div className="recommendation-icon">★</div>

              <h2>Ready to Recommend</h2>

              <p>
                Select an optimization goal and generate
                your architecture recommendation.
              </p>
            </div>

          ) : (

            <div className="recommendation-card">

              <span>RECOMMENDED ARCHITECTURE</span>

              <div className="recommendation-icon">
                ★
              </div>

              <h2>{recommendation.name}</h2>

              <p>{recommendation.reason}</p>

              <div className="recommendation-value">
                {recommendation.value}
              </div>

            </div>

          )}

        </div>

      </div>

    </div>
  );
}

export default Recommendation;