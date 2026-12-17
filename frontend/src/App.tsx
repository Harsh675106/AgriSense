import React, { Suspense, lazy } from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import DashboardLayout from "./layouts/DashboardLayout";
import ApiService from "./services/api";
import AppErrorBoundary from "./components/AppErrorBoundary";

// Each page is its own chunk, so the login screen doesn't download Leaflet/Geoman
// and every route only fetches what it needs.
const Landing = lazy(() => import("./pages/Landing"));
const Home = lazy(() => import("./pages/Home"));
const Login = lazy(() => import("./pages/Login"));
const Register = lazy(() => import("./pages/Register"));
const Dashboard = lazy(() => import("./pages/Dashboard"));
const CropAnalysisPage = lazy(() => import("./pages/CropAnalysisPage"));
const MoistureAnalysisPage = lazy(() => import("./pages/MoistureAnalysisPage"));
const History = lazy(() => import("./pages/History"));
const WeatherPage = lazy(() => import("./pages/Weather/WeatherPage"));
const PunjabIntelligence = lazy(() => import("./pages/PunjabIntelligence"));
const Settings = lazy(() => import("./pages/Settings"));

const ProtectedRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  if (!ApiService.isAuthenticated()) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
};

const RouteFallback: React.FC = () => (
  <div className="route-loading" role="status" aria-label="Loading">
    <span className="spinner" />
  </div>
);

function App() {
  return (
    <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <AppErrorBoundary>
      <Suspense fallback={<RouteFallback />}>
        <Routes>
          {/* Everyone lands here first; signed-in users get an "Open dashboard" button */}
          <Route path="/" element={<Landing />} />
          <Route path="/welcome" element={<Navigate to="/" replace />} />
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />

          <Route
            element={
              <ProtectedRoute>
                <DashboardLayout />
              </ProtectedRoute>
            }
          >
            <Route path="/home" element={<Home />} />
            <Route path="/area-selection" element={<Dashboard />} />
            <Route path="/crop-analysis" element={<CropAnalysisPage />} />
            <Route path="/moisture-analysis" element={<MoistureAnalysisPage />} />
            <Route path="/history" element={<History />} />
            <Route path="/weather" element={<WeatherPage />} />
            <Route path="/punjab" element={<PunjabIntelligence />} />
            <Route path="/settings" element={<Settings />} />
          </Route>

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
      </AppErrorBoundary>
    </BrowserRouter>
  );
}

export default App;
