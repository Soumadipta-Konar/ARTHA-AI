import { lazy, Suspense, useEffect, useState, type ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { fetchHealth } from "./api/client";
import { Navbar } from "./components/Navbar";
import { RoleProvider, useViewerRole } from "./context/RoleContext";
import { AccessDeniedPage } from "./pages/AccessDeniedPage";
import { AccountSettingsPage } from "./pages/AccountSettingsPage";
import { BuyerHistoryPage } from "./pages/BuyerHistoryPage";
import { HomePage } from "./pages/HomePage";
import { LoginPage } from "./pages/LoginPage";
import { MarketplacePage } from "./pages/MarketplacePage";
import { NegotiationPage } from "./pages/NegotiationPage";
import { ProductDetailPage } from "./pages/ProductDetailPage";
import { ResultsPage } from "./pages/ResultsPage";
import type { HealthStatus } from "./types/api";

const DeveloperHubPage = lazy(() =>
  import("./pages/DeveloperHubPage").then((m) => ({ default: m.DeveloperHubPage }))
);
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

function RequireAuth({ children }: { children: ReactNode }) {
  const { account } = useViewerRole();
  const location = useLocation();
  if (!account) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }
  return <>{children}</>;
}

function RequireDeveloper({ children }: { children: ReactNode }) {
  const { account, role } = useViewerRole();
  const location = useLocation();
  if (!account) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }
  if (role !== "developer") {
    return <AccessDeniedPage requiredRole="developer" />;
  }
  return <>{children}</>;
}

function Workspace() {
  const location = useLocation();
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
              {/* Public & Buyer Workspace */}
              <Route path="/" element={<HomePage />} />
              <Route path="/marketplace" element={<MarketplacePage />} />
              <Route path="/products/:productId" element={<ProductDetailPage />} />
              <Route path="/login" element={<LoginPage />} />
              <Route path="/arena" element={<RequireAuth><NegotiationPage /></RequireAuth>} />
              <Route path="/negotiate/:sessionId" element={<RequireAuth><NegotiationPage /></RequireAuth>} />
              <Route path="/results/:sessionId" element={<RequireAuth><ResultsPage /></RequireAuth>} />
              <Route path="/history" element={<RequireAuth><BuyerHistoryPage /></RequireAuth>} />
              <Route path="/account" element={<RequireAuth><AccountSettingsPage /></RequireAuth>} />

              {/* Protected Developer Workspace */}
              <Route path="/developer" element={<RequireDeveloper><DeveloperHubPage /></RequireDeveloper>} />
              <Route path="/developer/observatory" element={<RequireDeveloper><ObservatoryPage /></RequireDeveloper>} />
              <Route path="/developer/graph" element={<RequireDeveloper><GraphExplorerPage /></RequireDeveloper>} />
              <Route path="/developer/strategy-lab" element={<RequireDeveloper><StrategyLabPage /></RequireDeveloper>} />
              <Route path="/developer/analytics" element={<RequireDeveloper><AnalyticsPage /></RequireDeveloper>} />
              <Route path="/developer/analytics/:sessionId" element={<RequireDeveloper><AnalyticsPage /></RequireDeveloper>} />
              <Route path="/developer/results/:sessionId" element={<RequireDeveloper><ResultsPage forceDeveloperView /></RequireDeveloper>} />

              {/* Legacy technical URLs remain strictly protected */}
              <Route path="/graph" element={<RequireDeveloper><Navigate to="/developer/graph" replace /></RequireDeveloper>} />
              <Route path="/observatory" element={<RequireDeveloper><Navigate to="/developer/observatory" replace /></RequireDeveloper>} />
              <Route path="/strategy-lab" element={<RequireDeveloper><Navigate to="/developer/strategy-lab" replace /></RequireDeveloper>} />
              <Route path="/analytics" element={<RequireDeveloper><Navigate to="/developer/analytics" replace /></RequireDeveloper>} />
              <Route path="/analytics/:sessionId" element={<RequireDeveloper><AnalyticsPage /></RequireDeveloper>} />

              {/* Business workspace placeholder (deferred pending merchant ownership schema) */}
              <Route path="/business/*" element={<RequireAuth><AccessDeniedPage requiredRole="business" /></RequireAuth>} />

              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </div>
        </Suspense>
      </main>
    </div>
  );
}

export function AppContent() {
  return (
    <RoleProvider>
      <Workspace />
    </RoleProvider>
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
