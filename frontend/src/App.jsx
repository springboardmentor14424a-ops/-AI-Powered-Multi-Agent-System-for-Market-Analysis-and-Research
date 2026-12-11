import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { ResearchProvider } from "./context/ResearchContext";
import AppLayout from "./components/AppLayout";
import LandingPage from "./pages/LandingPage";
import Login from "./pages/Login";
import Register from "./pages/Register";
import Dashboard from "./pages/Dashboard";
import StockResearchPage from "./pages/StockResearchPage";
import FundamentalAgentPage from "./pages/agents/FundamentalAgentPage";
import TechnicalAgentPage from "./pages/agents/TechnicalAgentPage";
import NewsAgentPage from "./pages/agents/NewsAgentPage";
import RiskAgentPage from "./pages/agents/RiskAgentPage";
import ReportAgentPage from "./pages/agents/ReportAgentPage";

function syncTokenFromUrl() {
  const params = new URLSearchParams(window.location.search);
  const urlToken = params.get("token") || params.get("access_token");

  if (urlToken) {
    localStorage.setItem("token", urlToken);
    localStorage.setItem("access_token", urlToken);
    window.history.replaceState({}, document.title, window.location.pathname);
  }
}

function ProtectedRoute({ children }) {
  syncTokenFromUrl();
  const token =
    localStorage.getItem("token") || localStorage.getItem("access_token");
  return token ? children : <Navigate to="/login" replace />;
}

export default function App() {
  syncTokenFromUrl();

  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />

        {/* Protected Multi-Page Workspace with Shared ResearchContext & Sidebar */}
        <Route
          element={
            <ProtectedRoute>
              <ResearchProvider>
                <AppLayout />
              </ResearchProvider>
            </ProtectedRoute>
          }
        >
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/research" element={<StockResearchPage />} />
          <Route path="/agents/fundamental" element={<FundamentalAgentPage />} />
          <Route path="/agents/technical" element={<TechnicalAgentPage />} />
          <Route path="/agents/news" element={<NewsAgentPage />} />
          <Route path="/agents/risk" element={<RiskAgentPage />} />
          <Route path="/agents/report" element={<ReportAgentPage />} />
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}