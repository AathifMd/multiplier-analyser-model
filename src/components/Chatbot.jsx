import { useEffect, useMemo, useRef, useState } from "react";

import { usePrediction } from "../context/usePrediction.js";

const defaultMessages = [
  {
    id: 1,
    sender: "assistant",
    text: "Welcome to ZENTRA. Ask about VLSI synthesis, multiplier architecture, or how to interpret a prediction.",
  },
];

function Chatbot() {
  const { predictionState, reportContext, assistantRequest } = usePrediction();
  const architecture = predictionState.architecture;
  const bitWidth = predictionState.bitWidth;
  const model = predictionState.model;
  const prediction = predictionState.prediction;

  const [isOpen, setIsOpen] = useState(false);
  const [value, setValue] = useState("");
  const [messages, setMessages] = useState(defaultMessages);
  const handledAssistantRequest = useRef(0);

  const suggestedQuestions = useMemo(
    () => reportContext
      ? [
          "What is LUT utilization?",
          "Explain the timing results.",
          "Why is delay important?",
          "What does DSP usage mean?",
          "Explain this report simply.",
          "Should I add this report to the dataset?",
        ]
      : [
          "Explain this prediction",
          "Why is only LUT predicted?",
          "What is a LUT?",
          "What does the holdout MAE mean?",
        ],
    [reportContext]
  );

  useEffect(() => {
    if (assistantRequest === 0 || handledAssistantRequest.current === assistantRequest) {
      return;
    }

    handledAssistantRequest.current = assistantRequest;
    setIsOpen(true);
    setMessages((previous) => [
      ...previous,
      {
        id: Date.now(),
        sender: "assistant",
        text: reportContext
          ? `I can explain the analyzed report ${reportContext.fileName}. I will only refer to values extracted from the report; unavailable metrics remain N/A.`
          : "No analyzed report is currently available. Upload and analyze a Vivado report to discuss its extracted metrics.",
      },
    ]);
  }, [assistantRequest, reportContext]);

  const createReply = (text) => {
    const normalized = text.toLowerCase();

    if (
      reportContext &&
      (normalized.includes("report") || normalized.includes("timing") || normalized.includes("lut") ||
        normalized.includes("dsp") || normalized.includes("power") || normalized.includes("register") ||
        normalized.includes("bram") || normalized.includes("delay"))
    ) {
      if (
        normalized.includes("explain this report") ||
        normalized.includes("what does this report mean") ||
        normalized.includes("explain this simply")
      ) {
        const resources = reportContext.resources;
        const timing = reportContext.timing;
        const resourceText = [
          `LUT ${resources.lut.value ?? "N/A"}`,
          `registers ${resources.registers.value ?? "N/A"}`,
          `DSP ${resources.dsp.value ?? "N/A"}`,
          `BRAM ${resources.bram.value ?? "N/A"}`,
        ].join(", ");
        const timingText = timing.delay !== null ? `Data path delay is ${timing.delay} ns.` : "Data path delay is not available in the report.";
        return `${reportContext.fileName} is a ${reportContext.reportType} report. Extracted resources: ${resourceText}. ${timingText} Missing values are not inferred.`;
      }

      if (normalized.includes("should i add") || normalized.includes("dataset")) {
        return "Uploaded reports are analyzed in memory. They are not automatically added to training because an upload alone cannot verify its run configuration or provenance. The curated dataset is rebuilt only from reports declared by Vivado run metadata.";
      }

      if (normalized.includes("timing") || normalized.includes("delay") || normalized.includes("slack")) {
        const timing = reportContext.timing;
        const values = [
          timing.clockPeriod !== null && `clock period ${timing.clockPeriod} ns`,
          timing.delay !== null && `data path delay ${timing.delay} ns`,
          timing.setupSlack !== null && `setup slack ${timing.setupSlack} ns`,
          timing.holdSlack !== null && `hold slack ${timing.holdSlack} ns`,
          timing.maxFrequency !== null && `maximum frequency ${timing.maxFrequency}`,
        ].filter(Boolean);
        return values.length
          ? `The report contains ${values.join(", ")}. Slack describes timing margin relative to the report's constraints; a negative setup slack indicates a timing violation.`
          : "Timing information is not available in the analyzed report.";
      }

      if (normalized.includes("dsp")) {
        return reportContext.resources.dsp.value !== null
          ? `The report lists ${reportContext.resources.dsp.value} DSP block(s). DSP blocks are dedicated FPGA resources commonly used for arithmetic operations such as multiplication.`
          : "DSP usage is not available in the analyzed report.";
      }

      if (normalized.includes("register")) {
        return reportContext.resources.registers.value !== null
          ? `The report lists ${reportContext.resources.registers.value} register(s). Registers are sequential FPGA elements that store state between clock events.`
          : "Register usage is not available in the analyzed report.";
      }

      if (normalized.includes("bram")) {
        return reportContext.resources.bram.value !== null
          ? `The report lists ${reportContext.resources.bram.value} BRAM block(s). BRAM is dedicated block memory available in the FPGA.`
          : "BRAM usage is not available in the analyzed report.";
      }

      if (normalized.includes("power")) {
        const power = reportContext.power;
        const values = [
          power.total !== null && `total ${power.total}`,
          power.dynamic !== null && `dynamic ${power.dynamic}`,
          power.static !== null && `static ${power.static}`,
        ].filter(Boolean);
        return values.length
          ? `The report contains ${values.join(", ")}. These are reported power values; no missing component is estimated.`
          : "Power data is not available in the analyzed report.";
      }

      if (normalized.includes("lut")) {
        return reportContext.resources.lut.value !== null
          ? `The report lists ${reportContext.resources.lut.value} LUT(s). LUTs (look-up tables) implement combinational logic in an FPGA; the report utilization is ${reportContext.resources.lut.utilization ?? "not available"}.`
          : "LUT information was not found in the analyzed report.";
      }
    }

    if (normalized.includes("what is zentra")) {
      return "ZENTRA is a VLSI research tool that analyzes Vivado reports, makes predictions only for validated targets and measured input combinations, and explains the evidence and limitations.";
    }

    if (normalized.includes("lut")) {
      return "LUT stands for Look-Up Table. It is a measure of FPGA resource usage, so higher LUT values generally indicate more hardware area demand.";
    }

    if (normalized.includes("what is synthesis")) {
      return "Synthesis is the process of turning a hardware design into a gate-level or FPGA implementation that can be evaluated for speed, area, and power.";
    }

    if (normalized.includes("dadda") || normalized.includes("wallace") || normalized.includes("braun")) {
      return "A multiplier architecture like Dadda or Wallace changes how partial products are reduced and accumulated. These choices affect area, delay, and power trade-offs.";
    }

    if (normalized.includes("random forest") || normalized.includes("why use random")) {
      return "Random Forest is useful for capturing nonlinear relationships between architectural parameters and synthesis metrics without needing a complex deep learning pipeline.";
    }

    if (normalized.includes("delay")) {
      return "Delay indicates how long a signal takes to propagate through the design. Lower delay usually means faster operation, but it may come with a resource or power trade-off.";
    }

    if (normalized.includes("power")) {
      return "Power is an estimate of the electrical energy demand of the implementation. It matters because designs need to balance speed and resource usage with efficiency.";
    }

    if (
      normalized.includes("explain this prediction") ||
      normalized.includes("explain my prediction") ||
      normalized.includes("what does my prediction mean") ||
      normalized.includes("my lut") ||
      normalized.includes("my prediction")
    ) {
      if (!prediction) {
        return "No prediction has been generated yet. Select a configuration present in the validated dataset and run the trained backend model.";
      }

      return `For the ${architecture} architecture at ${bitWidth}-bit, the trained ${model ?? "backend"} model estimates ${prediction.value?.toFixed?.(1) ?? prediction.lut} placed LUTs. This target was trained from validated Vivado observations and evaluated on a grouped holdout set. It is an estimate, not a replacement for running Vivado. Timing and power are not predicted because the current dataset does not contain validated targets for them.`;
    }

    if (normalized.includes("holdout") || normalized.includes("mae")) {
      const mae = predictionState.prediction?.metrics?.mae;
      return mae === undefined
        ? "Holdout MAE is the mean absolute difference between model estimates and real target values on records withheld from training. Run a prediction to see the measured LUT error for the current model."
        : `The model's grouped-holdout mean absolute error is ${mae.toFixed(2)} LUTs. It is an evaluation summary for held-out records, not a per-prediction uncertainty interval.`;
    }

    if (normalized.includes("why") && (normalized.includes("only lut") || normalized.includes("no delay") || normalized.includes("power"))) {
      return "The Vivado timing reports have no user-specified constraints, so there is no trustworthy delay label; the routed power report confidence is low. ZENTRA therefore trains only the source-verified LUT target rather than filling missing metrics with estimates.";
    }

    if (normalized.includes("what is a")) {
      return "ZENTRA focuses on explaining synthesis metrics and multiplier architecture selection in an accessible way so the design trade-offs are easier to understand.";
    }

    if (normalized.includes("why is delay important") || normalized.includes("why is power important")) {
      return "Delay and power are important because they define how fast a design runs and how much energy it consumes. In FPGA design, these metrics often drive architecture selection for performance-sensitive applications.";
    }

    return "I can help explain ZENTRA, multiplier architecture choices, LUT utilization, delay, power, and the meaning of prediction outputs. If you want, ask: What is LUT? or Explain my prediction.";
  };

  const handleSend = () => {
    if (!value.trim()) {
      return;
    }

    const question = value.trim();
    const assistantReply = createReply(question);

    setMessages((previous) => [
      ...previous,
      { id: Date.now(), sender: "user", text: question },
      { id: Date.now() + 1, sender: "assistant", text: assistantReply },
    ]);
    setValue("");
  };

  const handleSuggestionClick = (question) => {
    setValue(question);
    setTimeout(() => {
      const answer = createReply(question);
      setMessages((previous) => [
        ...previous,
        { id: Date.now(), sender: "user", text: question },
        { id: Date.now() + 1, sender: "assistant", text: answer },
      ]);
    }, 0);
  };

  const clearChat = () => {
    setMessages(defaultMessages);
    setValue("");
  };

  return (
    <>
      <button
        type="button"
        className="chat-launcher"
        onClick={() => setIsOpen((previous) => !previous)}
        aria-label="Ask ZENTRA Assistant"
        title="Ask ZENTRA Assistant"
      >
        🤖
      </button>

      {isOpen && (
        <div className="chat-panel" role="dialog" aria-label="ZENTRA Assistant chat panel">
          <div className="chat-header">
            <div>
              <h3>ZENTRA Assistant</h3>
              <p>Your VLSI Synthesis Assistant</p>
            </div>
            <button type="button" className="close-chat" onClick={() => setIsOpen(false)} aria-label="Close chat">
              ×
            </button>
          </div>

          <div className="chat-suggestions">
            {suggestedQuestions.map((question) => (
              <button type="button" key={question} className="suggestion-chip" onClick={() => handleSuggestionClick(question)}>
                {question}
              </button>
            ))}
          </div>

          <div className="chat-body">
            {messages.map((message) => (
              <div key={message.id} className={`chat-bubble ${message.sender}`}>
                {message.text}
              </div>
            ))}
          </div>

          <div className="chat-input-row">
            <input
              type="text"
              value={value}
              onChange={(event) => setValue(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") {
                  handleSend();
                }
              }}
              placeholder="Ask about the project or prediction..."
              aria-label="Chat message input"
            />
            <button type="button" className="send-btn" onClick={handleSend}>
              Send
            </button>
          </div>

          <button type="button" className="clear-chat" onClick={clearChat}>
            Clear chat
          </button>
        </div>
      )}
    </>
  );
}

export default Chatbot;
