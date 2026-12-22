import { NavLink, Route, Routes } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "./lib/api";
import Today from "./pages/Today.jsx";
import Review from "./pages/Review.jsx";
import Tracker from "./pages/Tracker.jsx";
import Settings from "./pages/Settings.jsx";
import Resume from "./pages/Resume.jsx";

function NavItem({ to, children, badge }) {
  return (
    <NavLink
      to={to}
      end
      className={({ isActive }) =>
        `flex items-center justify-between gap-2 whitespace-nowrap rounded px-3 py-2 text-[15px] ${
          isActive ? "bg-ink text-white" : "text-ink hover:bg-white"
        }`
      }
    >
      <span>{children}</span>
      {badge ? (
        <span className="min-w-6 rounded-full bg-go px-1.5 text-center text-xs font-semibold leading-5 text-white">{badge}</span>
      ) : null}
    </NavLink>
  );
}

export default function App() {
  const { data: status } = useQuery({ queryKey: ["status"], queryFn: () => api("/api/status"), refetchInterval: 5000 });
  return (
    <div className="min-h-screen md:grid md:grid-cols-[220px_1fr]">
      <aside className="border-b border-rule bg-paper px-4 py-5 md:sticky md:top-0 md:h-screen md:border-b-0 md:border-r">
        <div className="mb-6 px-3">
          <div className="font-display text-xl font-extrabold leading-tight">Job Hunt Desk</div>
          <div className="text-sm text-pencil">
            {status?.ai?.enabled ? `AI: ${status.ai.model}` : "AI off (keyword mode)"}
          </div>
        </div>
        <nav className="flex gap-1 overflow-x-auto md:flex-col">
          <NavItem to="/">Today</NavItem>
          <NavItem to="/review" badge={status?.waiting_packages}>Review</NavItem>
          <NavItem to="/tracker">Tracker</NavItem>
          <NavItem to="/resume">Master resume</NavItem>
          <NavItem to="/settings">Settings</NavItem>
        </nav>
        <p className="mt-8 hidden px-3 text-xs leading-relaxed text-pencil md:block">
          Nothing is sent from here. Approved emails become drafts you send yourself.
        </p>
      </aside>
      <main className="min-w-0 px-5 py-6 md:px-10 md:py-8">
        <Routes>
          <Route path="/" element={<Today status={status} />} />
          <Route path="/review" element={<Review />} />
          <Route path="/tracker" element={<Tracker />} />
          <Route path="/resume" element={<Resume />} />
          <Route path="/settings" element={<Settings />} />
        </Routes>
      </main>
    </div>
  );
}
