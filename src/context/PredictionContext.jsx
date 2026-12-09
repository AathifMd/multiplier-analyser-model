import { useState } from "react";

import { PredictionContext } from "./prediction-context.js";

export function PredictionProvider({ children }) {
  const [predictionState, setPredictionState] = useState({
    target: "lut_placed",
    architecture: "Array",
    adderType: "CIA",
    bitWidth: "4",
    model: null,
    prediction: null,
  });
  const [reportContext, setReportContext] = useState(null);
  const [assistantRequest, setAssistantRequest] = useState(0);

  const explainReport = (report) => {
    setReportContext(report);
    setAssistantRequest((request) => request + 1);
  };

  return (
    <PredictionContext.Provider
      value={{
        predictionState,
        setPredictionState,
        reportContext,
        setReportContext,
        assistantRequest,
        explainReport,
      }}
    >
      {children}
    </PredictionContext.Provider>
  );
}
