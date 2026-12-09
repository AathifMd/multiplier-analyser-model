import { useContext } from "react";

import { PredictionContext } from "./prediction-context.js";

export function usePrediction() {
  const context = useContext(PredictionContext);

  if (!context) {
    throw new Error("usePrediction must be used within a PredictionProvider");
  }

  return context;
}
