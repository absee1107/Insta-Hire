import { Download } from "lucide-react";
import { downloadProtectedFile } from "../api/client";
import { useToast } from "../hooks/useToast";
import type { DocumentItem } from "../types/api";

export function FileLinks({ documents }: { documents: DocumentItem[] }) {
  const { pushToast } = useToast();

  if (documents.length === 0) {
    return <p className="text-sm text-slate-500">No artifacts generated yet.</p>;
  }

  const handleDownload = async (doc: DocumentItem) => {
    const filename = doc.file_path.split(/[/\\]/).pop() || `${doc.kind.toLowerCase()}.bin`;
    try {
      await downloadProtectedFile(`/files/${doc.id}`, filename);
    } catch {
      pushToast(`Failed to download ${filename}`, "error");
    }
  };

  return (
    <div className="flex flex-wrap gap-2">
      {documents.map((doc) => (
        <button
          key={doc.id}
          type="button"
          onClick={() => void handleDownload(doc)}
          className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-1.5 text-xs font-medium hover:bg-slate-50 dark:hover:bg-slate-700"
        >
          <Download className="h-3.5 w-3.5" />
          <span>{doc.kind}</span>
          <span className="text-slate-400">v{doc.version}</span>
        </button>
      ))}
    </div>
  );
}
