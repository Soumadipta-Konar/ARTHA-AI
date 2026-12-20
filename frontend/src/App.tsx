import { lazy, Suspense, useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { fetchHealth } from "./api/client";
import { Navbar } from "./components/Navbar";
import { RoleProvider, useViewerRole } from "./context/RoleContext";
import { LoginPage } from "./pages/LoginPage";
import { HomePage } from "./pages/HomePage";
import { MarketplacePage } from "./pages/MarketplacePage";
import { NegotiationPage } from "./pages/NegotiationPage";
import { ProductDetailPage } from "./pages/ProductDetailPage";
import { ResultsPage } from "./pages/ResultsPage";
import type { HealthStatus } from "./types/api";

const GraphExplorerPage = lazy(() =>
  import("./pages/GraphExplorerPage").then((m) => ({ default: m.GraphExplorerPage }))
);
const ObservatoryPage = lazy(() =>
  import("./pages/ObservatoryPage").then((m) => ({ default: m.ObservatoryPage }))
);
const StrategyLabPage = lazy(() =>
  import("./pages/StrategyLabPage").then((m) => ({ default: m.StrategyLabPage }))
);
const AnalyticsPage = lazy(() =>
  import("./pages/AnalyticsPage").then((m) => ({ default: m.AnalyticsPage }))
);

function PageLoader() {
  return (
    <div className="mx-auto max-w-[1440px] px-4 py-8 sm:px-6">
      <div className="h-72 shimmer rounded-card border border-subtle" />
    </div>
  );
}

function Workspace() {
  const { account, role } = useViewerRole();
  const location = useLocation();
  const arena = account ? <NegotiationPage /> : <LoginPage />;
  const analytics = !account ? <LoginPage /> : role === "developer" ? <AnalyticsPage /> : <Navigate to="/arena" replace />;
  const [health, setHealth] = useState<HealthStatus | null>(null);

  useEffect(() => {
    fetchHealth()
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  return (
      <div className="min-h-screen bg-canvas text-ink flex flex-col">
        <Navbar health={health} />
        <main className="flex-1">
          <Suspense fallback={<PageLoader />}>
            <div key={location.pathname.split("/")[1] || "home"} className="page-enter">
            <Routes location={location}>
              <Route path="/" element={<HomePage />} />
              <Route path="/marketplace" element={<MarketplacePage />} />
              <Route path="/products/:productId" element={<ProductDetailPage />} />
              <Route path="/login" element={<LoginPage />} />
              <Route path="/arena" element={arena} />
              <Route path="/negotiate/:sessionId" element={arena} />
              <Route path="/graph" element={<GraphExplorerPage />} />
              <Route path="/observatory" element={<ObservatoryPage />} />
              <Route path="/strategy-lab" element={<StrategyLabPage />} />
              <Route path="/results/:sessionId" element={role === "developer" ? <ResultsPage /> : arena} />
              <Route path="/analytics" element={analytics} />
              <Route path="/analytics/:sessionId" element={analytics} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
            </div>
          </Suspense>
        </main>
      </div>
  );
}

export function AppContent() {
  return <RoleProvider><Workspace /></RoleProvider>;
}

export function App() {
  return (
    <BrowserRouter>
      <AppContent />
    </BrowserRouter>
  );
}

export default App;
