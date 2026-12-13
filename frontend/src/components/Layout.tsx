import React, { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { NavLink } from "react-router-dom";
import {
  BookOpen,
  Briefcase,
  CheckSquare,
  FileSpreadsheet,
  FileText,
  HandCoins,
  History,
  Home,
  Inbox,
  KeyRound,
  LayoutDashboard,
  ListChecks,
  Mic,
  Moon,
  Plus,
  Settings,
  Sparkles,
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
  { to: "/interview-coach", label: "Interview Coach", icon: Mic },
  { to: "/story-bank", label: "Story Bank", icon: Sparkles },
  { to: "/learning-hub", label: "Learning Hub", icon: BookOpen },
  { to: "/freelance", label: "Freelance Bids", icon: HandCoins },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function Layout({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();
  const [dark, setDark] = useState(false);
  const [apiKeyInput, setApiKeyInput] = useState(() => getStoredApiKey());
  const [showKeyModal, setShowKeyModal] = useState(false);

  useEffect(() => {
    const onOpen = () => setShowKeyModal(true);
    window.addEventListener("jobpilot:open-api-key-modal", onOpen);
    return () => window.removeEventListener("jobpilot:open-api-key-modal", onOpen);
  }, []);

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

  const handleMasterExcelExport = async () => {
    try {
      await downloadProtectedFile("/exports/master-tracker.xlsx", "Job_Master_Tracker.xlsx");
      pushToast("Synced & downloaded Job_Master_Tracker.xlsx", "success");
    } catch {
      pushToast("Master Excel sync failed. Check API key in Settings.", "error");
    }
  };

  const handleSaveApiKey = (e: React.FormEvent) => {
    e.preventDefault();
    setStoredApiKey(apiKeyInput);
    setShowKeyModal(false);
    void queryClient.invalidateQueries();
    pushToast("API key stored for this browser session.", "success");
  };

  return (
    <div className="min-h-screen flex flex-col md:flex-row bg-[#F3F0FF] dark:bg-[#0F0E17]">
      {/* Mobile Compact Header */}
      <header className="md:hidden sticky top-0 z-30 flex items-center justify-between px-4 py-3 bg-white/95 dark:bg-[#171525]/95 backdrop-blur border-b border-[#A29BFE]/20 shadow-soft">
        <div className="flex items-center gap-2">
          <div className="h-8 w-8 rounded-xl bg-[#6C5CE7] text-white font-extrabold text-xs flex items-center justify-center shadow-purple">
            JP
          </div>
          <div>
            <span className="font-bold text-sm text-[#6C5CE7] dark:text-[#A29BFE]">JobPilot</span>
            <p className="text-[10px] text-[#636E72]">Jobspot AI Workspace</p>
          </div>
        </div>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => void handleExcelExport()}
            title="Download Excel Tracker"
            className="p-2 rounded-full bg-[#55EFC4]/25 text-[#007B5E] dark:text-[#55EFC4]"
          >
            <FileSpreadsheet className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={toggleDark}
            aria-label="Toggle dark mode mobile"
            className="p-2 rounded-full hover:bg-[#F3F0FF] dark:hover:bg-[#29234A]"
          >
            {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
        </div>
      </header>

      {/* Desktop Sidebar */}
      <aside className="hidden md:flex md:w-64 bg-white dark:bg-[#171525] border-r border-[#A29BFE]/25 flex-col shrink-0 shadow-soft">
        <div className="px-5 py-5 border-b border-[#A29BFE]/20 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-xl bg-[#6C5CE7] text-white font-extrabold text-sm flex items-center justify-center shadow-purple">
              JP
            </div>
            <div>
              <h1 className="text-lg font-bold tracking-tight text-[#6C5CE7] dark:text-[#A29BFE]">
                JobPilot
              </h1>
              <p className="text-[11px] text-[#636E72] dark:text-slate-400">Jobspot AI Copilot</p>
            </div>
          </div>
          <button
            type="button"
            onClick={toggleDark}
            aria-label="Toggle dark mode"
            className="p-2 rounded-full hover:bg-[#F3F0FF] dark:hover:bg-[#29234A] text-[#636E72]"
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
                `flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition-all ${
                  isActive
                    ? "bg-[#6C5CE7] text-white shadow-purple"
                    : "text-[#2D3436] dark:text-slate-300 hover:bg-[#F3F0FF] dark:hover:bg-[#29234A] hover:text-[#6C5CE7]"
                }`
              }
            >
              <Icon className="h-4 w-4" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="p-3.5 border-t border-[#A29BFE]/20 space-y-2">
          <button
            type="button"
            onClick={() => void handleExcelExport()}
            className="w-full inline-flex items-center justify-center gap-2 rounded-full bg-[#00B894] hover:bg-[#00A383] text-white px-4 py-2 text-xs font-semibold shadow-soft transition"
          >
            <FileSpreadsheet className="h-4 w-4" />
            <span>Download Excel</span>
          </button>
          <button
            type="button"
            onClick={() => void handleMasterExcelExport()}
            className="w-full inline-flex items-center justify-center gap-2 rounded-full border border-[#00B894]/50 text-[#007B5E] dark:text-[#55EFC4] px-3 py-1.5 text-xs font-semibold hover:bg-[#55EFC4]/15 transition"
          >
            <FileSpreadsheet className="h-3.5 w-3.5" />
            <span>Master Excel Log</span>
          </button>
          <button
            type="button"
            onClick={() => setShowKeyModal(true)}
            className="w-full inline-flex items-center justify-center gap-2 rounded-full border border-[#6C5CE7]/40 text-[#6C5CE7] dark:text-[#A29BFE] px-3 py-1.5 text-xs font-semibold hover:bg-[#F3F0FF] dark:hover:bg-[#29234A] transition"
          >
            <KeyRound className="h-3.5 w-3.5" />
            <span>{getStoredApiKey() ? "API Key Set" : "Set API Key"}</span>
          </button>
        </div>
      </aside>

      <main className="flex-1 p-4 md:p-8 pb-24 md:pb-8 max-w-7xl w-full mx-auto">{children}</main>

      {/* Mobile Floating Bottom Navigation Bar */}
      <nav
        aria-label="Mobile Navigation"
        className="md:hidden fixed bottom-0 inset-x-0 z-30 bg-white/95 dark:bg-[#171525]/95 backdrop-blur border-t border-[#A29BFE]/25 shadow-[0_-8px_20px_rgba(108,92,231,0.08)] px-3 py-2 flex items-center justify-around"
      >
        <NavLink
          to="/"
          end
          className={({ isActive }) =>
            `flex flex-col items-center gap-0.5 text-[10px] font-semibold ${
              isActive ? "text-[#6C5CE7]" : "text-[#636E72]"
            }`
          }
        >
          <Home className="h-5 w-5" />
          <span>Home</span>
        </NavLink>
        <NavLink
          to="/applications"
          className={({ isActive }) =>
            `flex flex-col items-center gap-0.5 text-[10px] font-semibold ${
              isActive ? "text-[#6C5CE7]" : "text-[#636E72]"
            }`
          }
        >
          <ListChecks className="h-5 w-5" />
          <span>Tracker</span>
        </NavLink>
        <NavLink
          to="/jobs"
          aria-label="Explore Jobs Action"
          className="-mt-7 h-12 w-12 rounded-full bg-[#6C5CE7] hover:bg-[#5A4BCC] text-white flex items-center justify-center shadow-purple-lg border-4 border-[#F3F0FF] dark:border-[#0F0E17]"
        >
          <Plus className="h-5 w-5" />
        </NavLink>
        <NavLink
          to="/interview-coach"
          className={({ isActive }) =>
            `flex flex-col items-center gap-0.5 text-[10px] font-semibold ${
              isActive ? "text-[#6C5CE7]" : "text-[#636E72]"
            }`
          }
        >
          <Mic className="h-5 w-5" />
          <span>Practice</span>
        </NavLink>
        <NavLink
          to="/learning-hub"
          className={({ isActive }) =>
            `flex flex-col items-center gap-0.5 text-[10px] font-semibold ${
              isActive ? "text-[#6C5CE7]" : "text-[#636E72]"
            }`
          }
        >
          <BookOpen className="h-5 w-5" />
          <span>Study</span>
        </NavLink>
      </nav>

      {showKeyModal && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
        >
          <form
            onSubmit={handleSaveApiKey}
            className="w-full max-w-md rounded-2xl bg-white dark:bg-[#171525] p-6 shadow-purple-lg border border-[#A29BFE]/30 space-y-4"
          >
            <h2 className="text-base font-semibold text-[#2D3436] dark:text-white">
              Enter Backend X-API-Key
            </h2>
            <p className="text-xs text-[#636E72] dark:text-slate-400">
              Local Vite development uses API_KEY from the root or backend .env file automatically.
              This browser key is a fallback for direct or deployed backend connections.
            </p>
            <input
              type="password"
              value={apiKeyInput}
              onChange={(e) => setApiKeyInput(e.target.value)}
              placeholder="Paste API_KEY from .env"
              className="w-full rounded-xl bg-[#F8F9FA] dark:bg-[#0F0E17] border border-[#E2E8F0] dark:border-slate-700 px-3 py-2.5 text-sm focus:outline-none focus:border-[#6C5CE7]"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowKeyModal(false)}
                className="rounded-full px-4 py-1.5 text-xs font-semibold border border-[#6C5CE7]/40 text-[#6C5CE7]"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded-full px-5 py-1.5 text-xs bg-[#6C5CE7] hover:bg-[#5A4BCC] text-white font-semibold shadow-purple"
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
