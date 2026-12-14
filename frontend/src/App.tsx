import { useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { fetchHealth } from "./api/client";
import { Navbar } from "./components/Navbar";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { HomePage } from "./pages/HomePage";
import { MarketplacePage } from "./pages/MarketplacePage";
import { NegotiationPage } from "./pages/NegotiationPage";
import { ProductDetailPage } from "./pages/ProductDetailPage";
import { ResultsPage } from "./pages/ResultsPage";
import type { HealthStatus } from "./types/api";

export function AppContent() {
  const [health, setHealth] = useState<HealthStatus | null>(null);

  useEffect(() => {
    fetchHealth()
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  return (
    <div className="min-h-screen bg-base text-ink flex flex-col">
      <Navbar
        apiHealthy={health?.status === "ok"}
        rlTrained={health?.rl_policy_trained}
      />
      <main className="flex-1">
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/marketplace" element={<MarketplacePage />} />
          <Route path="/products/:productId" element={<ProductDetailPage />} />
          <Route path="/negotiate/:sessionId" element={<NegotiationPage />} />
          <Route path="/results/:sessionId" element={<ResultsPage />} />
          <Route path="/analytics" element={<AnalyticsPage />} />
          <Route path="/analytics/:sessionId" element={<AnalyticsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  );
}

export function App() {
  return (
    <BrowserRouter>
      <AppContent />
    </BrowserRouter>
  );
}

export default App;
