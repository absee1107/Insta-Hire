import React, { useState } from "react";
import { NavLink } from "react-router-dom";
import {
  Briefcase,
  CheckSquare,
  FileSpreadsheet,
  FileText,
  History,
  Inbox,
  KeyRound,
  LayoutDashboard,
  ListChecks,
  Moon,
  Settings,
  Sun,
} from "lucide-react";
import { downloadProtectedFile, getStoredApiKey, setStoredApiKey } from "../api/client";
import { useToast } from "../hooks/useToast";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/jobs", label: "Jobs", icon: Briefcase },
  { to: "/applications", label: "Applications", icon: ListChecks },
  { to: "/approval-queue", label: "Approval Queue", icon: CheckSquare },
  { to: "/replies", label: "Replies", icon: Inbox },
  { to: "/resumes", label: "Resumes", icon: FileText },
  { to: "/runs", label: "Run History", icon: History },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function Layout({ children }: { children: React.ReactNode }) {
  const { pushToast } = useToast();
  const [dark, setDark] = useState(false);
  const [apiKeyInput, setApiKeyInput] = useState(() => getStoredApiKey());
  const [showKeyModal, setShowKeyModal] = useState(false);

  const toggleDark = () => {
    const next = !dark;
    setDark(next);
    document.documentElement.classList.toggle("dark", next);
  };

  const handleExcelExport = async () => {
    try {
      await downloadProtectedFile("/exports/tracker.xlsx", "Tracker.xlsx");
      pushToast("Downloaded Tracker.xlsx", "success");
    } catch {
      pushToast("Excel export failed. Check API key in Settings.", "error");
    }
  };

  const handleSaveApiKey = (e: React.FormEvent) => {
    e.preventDefault();
    setStoredApiKey(apiKeyInput);
    setShowKeyModal(false);
    pushToast("API key stored for this browser session.", "success");
  };

  return (
    <div className="min-h-screen flex flex-col md:flex-row">
      <aside className="w-full md:w-64 bg-white dark:bg-slate-900 border-b md:border-b-0 md:border-r border-slate-200 dark:border-slate-800 flex flex-col">
        <div className="px-5 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
          <div>
            <h1 className="text-lg font-bold tracking-tight text-brand-600 dark:text-brand-500">
              JobPilot
            </h1>
            <p className="text-xs text-slate-500">India Autonomous Job Console</p>
          </div>
          <button
            type="button"
            onClick={toggleDark}
            aria-label="Toggle dark mode"
            className="p-2 rounded-md hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
        </div>

        <nav aria-label="Primary Navigation" className="flex-1 p-3 space-y-1">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                `flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-brand-50 text-brand-700 dark:bg-brand-700/20 dark:text-brand-500"
                    : "text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
                }`
              }
            >
              <Icon className="h-4 w-4" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="p-3 border-t border-slate-200 dark:border-slate-800 space-y-2">
          <button
            type="button"
            onClick={() => void handleExcelExport()}
            className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white px-3 py-2 text-sm font-medium"
          >
            <FileSpreadsheet className="h-4 w-4" />
            <span>Download Excel</span>
          </button>
          <button
            type="button"
            onClick={() => setShowKeyModal(true)}
            className="w-full inline-flex items-center justify-center gap-2 rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-medium hover:bg-slate-50 dark:hover:bg-slate-800"
          >
            <KeyRound className="h-3.5 w-3.5" />
            <span>{getStoredApiKey() ? "API Key Set" : "Set API Key"}</span>
          </button>
        </div>
      </aside>

      <main className="flex-1 p-4 md:p-8 max-w-7xl w-full mx-auto">{children}</main>

      {showKeyModal && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
        >
          <form
            onSubmit={handleSaveApiKey}
            className="w-full max-w-md rounded-xl bg-white dark:bg-slate-900 p-6 shadow-xl border border-slate-200 dark:border-slate-800 space-y-4"
          >
            <h2 className="text-base font-semibold">Enter Backend X-API-Key</h2>
            <p className="text-xs text-slate-500">
              Stored only in sessionStorage for this tab; never persisted in source code.
            </p>
            <input
              type="password"
              value={apiKeyInput}
              onChange={(e) => setApiKeyInput(e.target.value)}
              placeholder="Paste API_KEY from .env"
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowKeyModal(false)}
                className="rounded-lg px-3 py-1.5 text-sm border border-slate-300 dark:border-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded-lg px-4 py-1.5 text-sm bg-brand-600 text-white font-medium"
              >
                Save
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
