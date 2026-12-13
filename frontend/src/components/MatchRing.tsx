interface MatchRingProps {
  score: number | null;
  size?: number;
}

export function MatchRing({ score, size = 48 }: MatchRingProps) {
  if (score === null || score === undefined) {
    return (
      <div
        style={{ width: size, height: size }}
        className="rounded-full border-2 border-dashed border-slate-300 dark:border-slate-700 flex items-center justify-center text-[11px] font-semibold text-[#636E72]"
      >
        —
      </div>
    );
  }

  const clamped = Math.max(0, Math.min(100, Math.round(score)));
  const strokeWidth = 4.5;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (clamped / 100) * circumference;

  const strokeColor =
    clamped >= 80 ? "#00B894" : clamped >= 70 ? "#FDCB6E" : "#FF7675";

  return (
    <div
      className="relative inline-flex items-center justify-center shrink-0"
      style={{ width: size, height: size }}
      aria-label={`Match score ${clamped} out of 100`}
    >
      <svg width={size} height={size} className="-rotate-90">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="transparent"
          stroke="rgba(162, 155, 254, 0.25)"
          strokeWidth={strokeWidth}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="transparent"
          stroke={strokeColor}
          strokeWidth={strokeWidth}
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          strokeLinecap="round"
        />
      </svg>
      <span className="absolute text-[11px] font-bold tabular-nums text-[#2D3436] dark:text-white">
        {clamped}%
      </span>
    </div>
  );
}
