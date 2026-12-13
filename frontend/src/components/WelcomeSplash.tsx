import { ArrowRight, Sparkles } from "lucide-react";

interface WelcomeSplashProps {
  candidateName: string;
  onDismiss: () => void;
}

export function WelcomeSplash({ candidateName, onDismiss }: WelcomeSplashProps) {
  const firstName = candidateName.trim().split(/\s+/)[0] || "Shashank";

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="JobPilot Onboarding Splash"
      className="fixed inset-0 z-50 bg-[#6C5CE7] text-white flex flex-col items-center justify-center p-6 text-center"
    >
      <div className="max-w-md w-full space-y-6">
        <div className="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3.5 py-1 text-xs font-semibold tracking-wide">
          <Sparkles className="h-3.5 w-3.5 text-[#55EFC4]" />
          <span>JOBSPOT WORKSPACE • AI CAREER COPILOT</span>
        </div>

        {/* Flat vector character / dream job illustration */}
        <svg
          width="190"
          height="160"
          viewBox="0 0 190 160"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          className="mx-auto"
          aria-hidden="true"
        >
          <circle cx="95" cy="80" r="66" fill="#A29BFE" fillOpacity="0.28" />
          <rect x="48" y="42" width="94" height="68" rx="16" fill="#FFFFFF" />
          <circle cx="75" cy="70" r="10" fill="#00CEC9" />
          <rect x="92" y="62" width="38" height="6" rx="3" fill="#6C5CE7" />
          <rect x="92" y="73" width="28" height="5" rx="2.5" fill="#A29BFE" />
          <rect x="64" y="88" width="62" height="10" rx="5" fill="#55EFC4" />
          <circle cx="144" cy="36" r="10" fill="#FDCB6E" />
          <circle cx="42" cy="112" r="7" fill="#FF7675" />
          <path d="M84 128L95 118L106 128" stroke="#FFFFFF" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" />
        </svg>

        <div className="space-y-2">
          <h2 className="text-2xl sm:text-3xl font-extrabold leading-tight">
            Welcome back, {firstName}.
          </h2>
          <p className="text-sm sm:text-base text-white/90">
            Let&apos;s find your next AI role, tailor every resume truthfully, and sharpen your interviews daily.
          </p>
        </div>

        <button
          type="button"
          onClick={onDismiss}
          className="inline-flex items-center justify-center gap-2 rounded-full bg-white text-[#5A4BCC] hover:bg-[#F3F0FF] px-7 py-3 text-sm font-bold shadow-purple-lg transition"
        >
          <span>Enter Workspace</span>
          <ArrowRight className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
}
