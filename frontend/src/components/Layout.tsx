import React, { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { NavLink } from "react-router-dom";
import {
  BookOpen,
  Briefcase,
  CheckSquare,
  FileSpreadsheet,
  FileText,
  GraduationCap,
  HandCoins,
  History,
  Home,
  Inbox,
  LayoutDashboard,
  ListChecks,
  Mic,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Plus,
  Settings,
  Sparkles,
  Sun,
  Upload,
} from "lucide-react";
import {
  downloadProtectedFile,
  extractApiKeyFromEnvFileText,
  getStoredApiKey,
  loginWithCredential,
  setStoredApiKey,
} from "../api/client";
import { useToast } from "../hooks/useToast";

const NAV_GROUPS = [
  {
    title: "Main",
    items: [
      { to: "/", label: "Dashboard", icon: LayoutDashboard },
      { to: "/jobs", label: "Jobs", icon: Briefcase },
      { to: "/applications", label: "Applications", icon: ListChecks },
    ],
  },
  {
    title: "Outreach",
    items: [
      { to: "/approval-queue", label: "Approval Queue", icon: CheckSquare },
      { to: "/replies", label: "Replies", icon: Inbox },
      { to: "/freelance", label: "Freelance Bids", icon: HandCoins },
    ],
  },
  {
    title: "Career Prep",
    items: [
      { to: "/trainer", label: "AI Trainer", icon: GraduationCap },
      { to: "/resumes", label: "Resumes", icon: FileText },
      { to: "/interview-coach", label: "Interview Coach", icon: Mic },
      { to: "/story-bank", label: "Story Bank", icon: Sparkles },
      { to: "/learning-hub", label: "Learning Hub", icon: BookOpen },
    ],
  },
  {
    title: "System",
    items: [
      { to: "/runs", label: "Run History", icon: History },
      { to: "/settings", label: "Settings", icon: Settings },
    ],
  },
];

function JobPilotLogoMark({ size = 38 }: { size?: number }) {
  return (
    <div
      style={{ width: size, height: size }}
      className="rounded-full bg-white flex items-center justify-center shadow-md shrink-0"
    >
      <svg width={Math.round(size * 0.6)} height={Math.round(size * 0.6)} viewBox="0 0 24 24" fill="none">
        <path
          d="M14.5 3.5V15.5C14.5 18.2614 12.2614 20.5 9.5 20.5C7.3 20.5 5.45 19.1 4.8 17.1"
          stroke="#40189D"
          strokeWidth="3.2"
          strokeLinecap="round"
        />
        <circle cx="17.5" cy="7.5" r="2.6" fill="#45A5FF" />
      </svg>
    </div>
  );
}

export function Layout({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();
  const [dark, setDark] = useState(false);
  const [collapsed, setCollapsed] = useState(() => {
    try {
      return localStorage.getItem("jobpilot_sidebar_collapsed") === "1";
    } catch {
      return false;
    }
  });
  const toggleCollapsed = () => {
    setCollapsed((prev) => {
      const next = !prev;
      try {
        localStorage.setItem("jobpilot_sidebar_collapsed", next ? "1" : "0");
      } catch {
        // ignore storage errors
      }
      return next;
    });
  };
  const [apiKeyInput, setApiKeyInput] = useState(() => getStoredApiKey());
  const [showKeyModal, setShowKeyModal] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);
  const [verifyingAuth, setVerifyingAuth] = useState(false);
  const envFileInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    const onOpen = () => {
      setAuthError(null);
      setApiKeyInput(getStoredApiKey());
      setShowKeyModal(true);
    };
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

  const verifyAndUnlock = async (rawCredential: string) => {
    setVerifyingAuth(true);
    setAuthError(null);
    const result = await loginWithCredential(rawCredential);
    setVerifyingAuth(false);
    if (!result.ok) {
      setAuthError(result.error || "Invalid credentials.");
      return;
    }
    setApiKeyInput(getStoredApiKey());
    setShowKeyModal(false);
    await queryClient.invalidateQueries();
    pushToast("Authenticated and connected to backend.", "success");
  };

  const handleSaveApiKey = (e: React.FormEvent) => {
    e.preventDefault();
    void verifyAndUnlock(apiKeyInput);
  };

  const handleEnvFileSelected = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    const text = await file.text();
    const extracted = extractApiKeyFromEnvFileText(text);
    if (!extracted) {
      setAuthError(`No API_KEY= entry found in ${file.name}.`);
      return;
    }
    setApiKeyInput(extracted);
    await verifyAndUnlock(extracted);
  };

  return (
    <div className="min-h-screen flex flex-col md:flex-row bg-[#F5F6FB] dark:bg-[#0E0C1A]">
      {/* Mobile Compact Header */}
      <header className="md:hidden sticky top-0 z-30 flex items-center justify-between px-4 py-3 bg-[#40189D] text-white shadow-md">
        <div className="flex items-center gap-2.5">
          <JobPilotLogoMark size={32} />
          <div>
            <span className="font-extrabold text-sm tracking-tight">JobPilot</span>
            <p className="text-[10px] text-white/70">AI Job Copilot</p>
          </div>
        </div>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => void handleExcelExport()}
            title="Download Excel Tracker"
            className="p-2 rounded-full bg-white/15 text-white hover:bg-white/25 transition"
          >
            <FileSpreadsheet className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={toggleDark}
            aria-label="Toggle dark mode mobile"
            className="p-2 rounded-full bg-white/15 text-white hover:bg-white/25 transition"
          >
            {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
        </div>
      </header>

      {/* Modernized Sticky Collapsible Jobie Deep-Purple Sidebar */}
      <aside
        className={`hidden md:flex sticky top-0 h-screen relative flex-col shrink-0 bg-gradient-to-b from-[#40189D] via-[#3A1591] to-[#2D0E75] text-white transition-all duration-200 ease-in-out shadow-purple-lg ${
          collapsed ? "md:w-[78px]" : "md:w-[252px]"
        }`}
      >
        {/* Always-visible floating edge toggle button */}
        <button
          type="button"
          onClick={toggleCollapsed}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          className="absolute -right-3 top-7 z-40 h-6 w-6 rounded-full bg-white text-[#40189D] border border-[#E8E3FA] shadow-md flex items-center justify-center hover:bg-[#F4F2FC] transition"
        >
          {collapsed ? (
            <PanelLeftOpen className="h-3.5 w-3.5" />
          ) : (
            <PanelLeftClose className="h-3.5 w-3.5" />
          )}
        </button>

        <div
          className={`flex items-center border-b border-white/10 shrink-0 ${
            collapsed ? "justify-center px-2 py-4" : "justify-between px-4 py-4"
          }`}
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <JobPilotLogoMark size={36} />
            {!collapsed && (
              <div className="min-w-0">
                <h1 className="text-lg font-extrabold tracking-tight text-white leading-tight">
                  JobPilot
                </h1>
                <p className="text-[10px] text-white/65 truncate">AI Job Portal Copilot</p>
              </div>
            )}
          </div>
          {!collapsed && (
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={toggleDark}
                aria-label="Toggle dark mode"
                title="Toggle theme"
                className="p-1.5 rounded-lg text-white/75 hover:text-white hover:bg-white/15 transition"
              >
                {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
              </button>
              <button
                type="button"
                onClick={toggleCollapsed}
                aria-label="Collapse sidebar header button"
                title="Collapse sidebar"
                className="p-1.5 rounded-lg text-white/75 hover:text-white hover:bg-white/15 transition"
              >
                <PanelLeftClose className="h-4 w-4" />
              </button>
            </div>
          )}
        </div>

        <nav
          aria-label="Primary Navigation"
          className={`flex-1 overflow-y-auto py-4 space-y-4 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden ${collapsed ? "px-2.5" : "pl-3 pr-0"}`}
        >
          {NAV_GROUPS.map((group) => (
            <div key={group.title} className="space-y-1">
              {!collapsed && (
                <p className="px-3.5 pb-1 text-[10px] font-bold uppercase tracking-widest text-white/45">
                  {group.title}
                </p>
              )}
              {group.items.map(({ to, label, icon: Icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  end={to === "/"}
                  title={collapsed ? label : undefined}
                  className={({ isActive }) =>
                    collapsed
                      ? `flex items-center justify-center h-11 w-full rounded-xl transition-all ${
                          isActive
                            ? "bg-white text-[#40189D] shadow-md"
                            : "text-white/75 hover:text-white hover:bg-white/12"
                        }`
                      : `flex items-center gap-3 px-4 py-2.5 text-[13.5px] font-medium transition-all ${
                          isActive
                            ? "bg-[#F5F6FB] dark:bg-[#0E0C1A] text-[#40189D] dark:text-white font-bold rounded-l-full shadow-sm"
                            : "text-white/80 hover:text-white hover:bg-white/10 rounded-l-full"
                        }`
                  }
                >
                  <Icon className="h-[18px] w-[18px] shrink-0" />
                  {!collapsed && <span className="truncate">{label}</span>}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>

        {/* Collapse / Expand Footer Control */}
        <div className="p-3 border-t border-white/10 flex items-center justify-center">
          <button
            type="button"
            onClick={toggleCollapsed}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className={`inline-flex items-center justify-center gap-2 rounded-xl bg-white/10 hover:bg-white/20 text-white text-xs font-semibold transition ${
              collapsed ? "h-10 w-10" : "w-full py-2 px-3"
            }`}
          >
            {collapsed ? (
              <PanelLeftOpen className="h-4 w-4" />
            ) : (
              <>
                <PanelLeftClose className="h-4 w-4" />
                <span>Collapse Sidebar</span>
              </>
            )}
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
          to="/settings"
          className={({ isActive }) =>
            `flex flex-col items-center gap-0.5 text-[10px] font-semibold ${
              isActive ? "text-[#6C5CE7]" : "text-[#636E72]"
            }`
          }
        >
          <Settings className="h-5 w-5" />
          <span>Profile</span>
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
              Unlock JobPilot
            </h2>
            <p className="text-xs text-[#636E72] dark:text-slate-400">
              Select your local <code>.env</code> or <code>secrets.txt</code> file to load{" "}
              <code>API_KEY</code> automatically, or paste your <code>API_KEY</code> (not{" "}
              <code>OPENAI_API_KEY</code> / <code>GEMINI_API_KEY</code>) or{" "}
              <code>DASHBOARD_PASSCODE</code>.
            </p>
            <div>
              <input
                ref={envFileInputRef}
                type="file"
                accept=".env,.txt,text/plain"
                aria-label="Load .env or secrets.txt file"
                onChange={(e) => void handleEnvFileSelected(e)}
                className="hidden"
              />
              <button
                type="button"
                disabled={verifyingAuth}
                onClick={() => envFileInputRef.current?.click()}
                className="w-full inline-flex items-center justify-center gap-2 rounded-xl border border-dashed border-[#6C5CE7]/60 bg-[#F3F0FF] dark:bg-[#29234A]/60 text-[#6C5CE7] dark:text-[#A29BFE] px-4 py-2.5 text-xs font-semibold hover:bg-[#E7E1FF] dark:hover:bg-[#29234A] transition disabled:opacity-50"
              >
                <Upload className="h-4 w-4" />
                <span>Load from .env or secrets.txt file</span>
              </button>
            </div>
            <textarea
              rows={2}
              value={apiKeyInput}
              onChange={(e) => setApiKeyInput(e.target.value)}
              placeholder="Paste API_KEY, passcode, or full .env text"
              className="w-full rounded-xl bg-[#F8F9FA] dark:bg-[#0F0E17] border border-[#E2E8F0] dark:border-slate-700 px-3 py-2 text-xs font-mono focus:outline-none focus:border-[#6C5CE7]"
            />
            {authError && (
              <p className="text-xs text-[#C0392B] dark:text-red-300 bg-[#FF7675]/15 rounded-lg px-3 py-2">
                {authError}
              </p>
            )}
            <div className="flex justify-between gap-2">
              <button
                type="button"
                disabled={verifyingAuth}
                onClick={() => {
                  setApiKeyInput("");
                  setAuthError(null);
                  setStoredApiKey("");
                  setShowKeyModal(false);
                  void queryClient.invalidateQueries();
                  pushToast("Cleared saved browser API key.", "info");
                }}
                className="rounded-full px-3.5 py-1.5 text-xs font-semibold border border-[#FF7675]/50 text-[#C0392B]"
              >
                Clear Key
              </button>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => setShowKeyModal(false)}
                  className="rounded-full px-4 py-1.5 text-xs font-semibold border border-[#6C5CE7]/40 text-[#6C5CE7]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={verifyingAuth}
                  className="rounded-full px-5 py-1.5 text-xs bg-[#6C5CE7] hover:bg-[#5A4BCC] text-white font-semibold shadow-purple disabled:opacity-50"
                >
                  {verifyingAuth ? "Verifying..." : "Unlock"}
                </button>
              </div>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
