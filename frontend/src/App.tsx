import { useState } from "react";
import { Navbar } from "./components/Navbar";
import { DashboardPage } from "./pages/DashboardPage";

export function App() {
  const [activeTab, setActiveTab] = useState<"overview" | "architecture">("overview");

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <Navbar activeTab={activeTab} onSelectTab={setActiveTab} />
      <DashboardPage activeTab={activeTab} />
    </div>
  );
}

export default App;
