import type { EmailItem } from "../types/api";
import { StatusBadge } from "./StatusBadge";

export function EmailPreview({ email }: { email: EmailItem }) {
  return (
    <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 dark:border-slate-800 pb-2">
        <div>
          <p className="text-xs text-slate-500">To: {email.to_addr || "Portal apply only"}</p>
          <p className="font-semibold text-sm">{email.subject}</p>
        </div>
        <StatusBadge value={email.status} />
      </div>
      <pre className="whitespace-pre-wrap font-sans text-sm text-slate-700 dark:text-slate-300">
        {email.body}
      </pre>
      {email.attachments.length > 0 && (
        <div className="text-xs text-slate-500">
          Attachments: {email.attachments.map((a) => a.split(/[/\\]/).pop()).join(", ")}
        </div>
      )}
    </div>
  );
}
