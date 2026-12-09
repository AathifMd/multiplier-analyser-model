import { BrowserRouter, Routes, Route } from "react-router-dom";

import SideBar from "./components/SideBar.jsx";
import Chatbot from "./components/Chatbot.jsx";
import { PredictionProvider } from "./context/PredictionContext.jsx";

import Overview from "./pages/Overview.jsx";
import Prediction from "./pages/Prediction.jsx";
import ReportAnalyzer from "./pages/ReportAnalyzer.jsx";

function App() {
  return (
    <PredictionProvider>
      <BrowserRouter>
        <div className="app-shell">
          <SideBar />

          <main className="main-content">
            <Routes>
              <Route path="/" element={<Overview />} />
              <Route path="/report-analyzer" element={<ReportAnalyzer />} />
              <Route path="/prediction" element={<Prediction />} />
            </Routes>
          </main>

          <Chatbot />
        </div>
      </BrowserRouter>
    </PredictionProvider>
  );
}

export default App;