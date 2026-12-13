import type { ReactNode } from "react";

interface EmptyStateProps {
  variant?: "searching" | "congrats" | "study" | "coach";
  title: string;
  description: string;
  action?: ReactNode;
  compact?: boolean;
}

export function EmptyState({
  variant = "searching",
  title,
  description,
  action,
  compact = false,
}: EmptyStateProps) {
  return (
    <div
      className={`rounded-2xl border border-dashed border-[#A29BFE]/50 bg-[#F3F0FF]/70 dark:bg-[#1E1B33] text-center flex flex-col items-center justify-center ${
        compact ? "p-4 gap-2" : "p-8 gap-3"
      }`}
    >
      <svg
        width={compact ? 64 : 112}
        height={compact ? 52 : 88}
        viewBox="0 0 120 96"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
      >
        <ellipse cx="60" cy="84" rx="44" ry="8" fill="#A29BFE" fillOpacity="0.25" />
        {variant === "congrats" ? (
          <>
            <rect x="30" y="18" width="60" height="54" rx="14" fill="#6C5CE7" />
            <circle cx="60" cy="45" r="14" fill="#55EFC4" />
            <path d="M53 45L58 50L68 40" stroke="#2D3436" strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round" />
            <circle cx="22" cy="24" r="4" fill="#FDCB6E" />
            <circle cx="98" cy="28" r="5" fill="#00CEC9" />
            <circle cx="94" cy="64" r="3" fill="#FF7675" />
          </>
        ) : variant === "study" ? (
          <>
            <rect x="24" y="24" width="36" height="48" rx="8" fill="#6C5CE7" />
            <rect x="60" y="24" width="36" height="48" rx="8" fill="#A29BFE" />
            <circle cx="88" cy="20" r="9" fill="#FDCB6E" />
            <path d="M32 38H50M32 48H46M68 38H86M68 48H82" stroke="#FFFFFF" strokeWidth="3" strokeLinecap="round" />
          </>
        ) : variant === "coach" ? (
          <>
            <rect x="26" y="22" width="68" height="46" rx="16" fill="#6C5CE7" />
            <circle cx="48" cy="45" r="5" fill="#FFFFFF" />
            <circle cx="60" cy="45" r="5" fill="#55EFC4" />
            <circle cx="72" cy="45" r="5" fill="#FFFFFF" />
            <path d="M44 68L36 78L56 68" fill="#6C5CE7" />
          </>
        ) : (
          <>
            <circle cx="54" cy="42" r="22" fill="#FFFFFF" stroke="#6C5CE7" strokeWidth="5" />
            <path d="M70 58L88 74" stroke="#6C5CE7" strokeWidth="6" strokeLinecap="round" />
            <circle cx="54" cy="42" r="10" fill="#00CEC9" fillOpacity="0.35" />
            <circle cx="92" cy="24" r="6" fill="#FDCB6E" />
            <circle cx="24" cy="64" r="4" fill="#55EFC4" />
          </>
        )}
      </svg>

      <div className="space-y-1 max-w-md">
        <h4 className={`font-semibold text-[#2D3436] dark:text-white ${compact ? "text-xs" : "text-sm"}`}>
          {title}
        </h4>
        <p className={`text-[#636E72] dark:text-slate-300 ${compact ? "text-[11px]" : "text-xs"}`}>
          {description}
        </p>
      </div>
      {action && <div className="pt-1">{action}</div>}
    </div>
  );
}
