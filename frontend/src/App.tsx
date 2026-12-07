import { Link, Route, Routes } from "react-router-dom";
import { AppLayout } from "./components/AppLayout";
import { Card } from "./components/Card";
import Dashboard from "./pages/Dashboard";
import Strategies from "./pages/Strategies";
import StrategyDetail from "./pages/StrategyDetail";
import PromotionCenter from "./pages/PromotionCenter";
import Backtests from "./pages/Backtests";
import Universe from "./pages/Universe";
import Markets from "./pages/Markets";
import Settings from "./pages/Settings";

function NotFound() {
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold text-text">Page not found</h1>
      <Card title="Unknown route">
        <p className="text-sm text-text-muted">
          No view matches this URL.{" "}
          <Link to="/" className="text-accent hover:underline">
            Return to Dashboard
          </Link>
          .
        </p>
      </Card>
    </div>
  );
}

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route path="/" element={<Dashboard />} />
        <Route path="/strategies" element={<Strategies />} />
        <Route path="/strategies/:name" element={<StrategyDetail />} />
        <Route path="/promotion" element={<PromotionCenter />} />
        <Route path="/backtests" element={<Backtests />} />
        <Route path="/universe" element={<Universe />} />
        <Route path="/markets" element={<Markets />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
