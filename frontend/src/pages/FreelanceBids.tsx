import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Copy, ExternalLink, HandCoins, Sparkles } from "lucide-react";
import { api } from "../api/client";
import { EmptyState } from "../components/EmptyState";
import { StatusBadge } from "../components/StatusBadge";
import { useToast } from "../hooks/useToast";

export function FreelanceBids() {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();
  const bidsQuery = useQuery({ queryKey: ["freelance-bids"], queryFn: () => api.listFreelanceBids() });

  const [title, setTitle] = useState("");
  const [platform, setPlatform] = useState("upwork");
  const [budgetText, setBudgetText] = useState("");
  const [url, setUrl] = useState("");
  const [jdText, setJdText] = useState("");
  const [editedProposals, setEditedProposals] = useState<Record<number, string>>({});

  const generateMutation = useMutation({
    mutationFn: () =>
      api.generateFreelanceBid({
        title: title.trim(),
        jd_text: jdText.trim(),
        platform,
        budget_text: budgetText.trim(),
        url: url.trim(),
      }),
    onSuccess: () => {
      pushToast("Freelance bid proposal generated & saved.", "success");
      setTitle("");
      setBudgetText("");
      setUrl("");
      setJdText("");
      void queryClient.invalidateQueries({ queryKey: ["freelance-bids"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const patchMutation = useMutation({
    mutationFn: ({ bidId, status, proposal_text }: { bidId: number; status?: string; proposal_text?: string }) =>
      api.updateFreelanceBid(bidId, { status, proposal_text }),
    onSuccess: () => {
      pushToast("Bid updated.", "success");
      void queryClient.invalidateQueries({ queryKey: ["freelance-bids"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !jdText.trim()) {
      pushToast("Enter a project title and brief description first.", "error");
      return;
    }
    generateMutation.mutate();
  };

  const bids = bidsQuery.data ?? [];

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold tracking-tight text-[#2D3436] dark:text-white">
          Freelance Bids
        </h2>
        <p className="text-sm text-[#636E72] dark:text-slate-400">
          Parse Upwork, Freelancer, Toptal, Fiverr, or Truelancer briefs into tailored, truthful bid
          proposals for human review before submitting.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="jobspot-card p-5 space-y-4">
        <div className="flex items-center gap-2 text-sm font-bold text-[#6C5CE7]">
          <Sparkles className="h-4 w-4" />
          <span>New Freelance Project Bid Draft</span>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 text-sm">
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Project Title (e.g. Build Enterprise GenAI RAG Copilot)"
            className="md:col-span-2 rounded-xl border border-[#E2E8F0] dark:border-slate-700 bg-transparent px-3.5 py-2"
          />
          <select
            value={platform}
            onChange={(e) => setPlatform(e.target.value)}
            aria-label="Freelance Platform"
            className="rounded-xl border border-[#E2E8F0] dark:border-slate-700 bg-white dark:bg-[#171525] px-3.5 py-2"
          >
            <option value="upwork">Upwork</option>
            <option value="freelancer">Freelancer.com</option>
            <option value="toptal">Toptal</option>
            <option value="fiverr">Fiverr</option>
            <option value="truelancer">Truelancer</option>
          </select>
          <input
            value={budgetText}
            onChange={(e) => setBudgetText(e.target.value)}
            placeholder="Budget (e.g. USD 1500 - 2500)"
            className="rounded-xl border border-[#E2E8F0] dark:border-slate-700 bg-transparent px-3.5 py-2"
          />
        </div>
        <input
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          placeholder="Direct Project URL (optional)"
          className="w-full rounded-xl border border-[#E2E8F0] dark:border-slate-700 bg-transparent px-3.5 py-2 text-sm"
        />
        <textarea
          rows={3}
          value={jdText}
          onChange={(e) => setJdText(e.target.value)}
          placeholder="Paste client project brief or scope requirements here..."
          className="w-full rounded-xl border border-[#E2E8F0] dark:border-slate-700 bg-transparent px-3.5 py-2 text-sm"
        />
        <button
          type="submit"
          disabled={generateMutation.isPending}
          className="inline-flex items-center gap-2 rounded-full bg-[#6C5CE7] hover:bg-[#5A4BCC] text-white px-5 py-2 text-xs font-semibold shadow-purple transition"
        >
          <HandCoins className="h-4 w-4" />
          <span>{generateMutation.isPending ? "Generating Proposal..." : "Generate Bid Proposal"}</span>
        </button>
      </form>

      {bidsQuery.isLoading ? (
        <p className="text-sm text-[#636E72]">Loading freelance bids...</p>
      ) : bids.length === 0 ? (
        <EmptyState
          variant="searching"
          title="No freelance bids drafted yet"
          description="Run the pipeline with Freelance Feeds enabled or paste a project brief above to draft your first proposal."
        />
      ) : (
        <div className="space-y-4">
          {bids.map((bid) => {
            const textVal = editedProposals[bid.id] ?? bid.proposal_text;
            return (
              <div key={bid.id} className="jobspot-card p-5 space-y-3">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="px-2.5 py-0.5 rounded-full text-[11px] font-bold uppercase bg-[#F3F0FF] text-[#6C5CE7]">
                        {bid.platform}
                      </span>
                      <StatusBadge value={bid.status} />
                      <span className="text-xs text-[#636E72] font-medium">
                        Rate: {bid.proposed_rate} • Timeline: {bid.estimated_timeline}
                      </span>
                    </div>
                    <h3 className="text-base font-bold text-[#2D3436] dark:text-white mt-1.5">
                      {bid.title}
                    </h3>
                  </div>
                  {bid.url && (
                    <a
                      href={bid.url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-xs font-semibold text-[#6C5CE7] hover:underline"
                    >
                      <span>Open Project</span>
                      <ExternalLink className="h-3.5 w-3.5" />
                    </a>
                  )}
                </div>

                {bid.skills.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {bid.skills.map((sk) => (
                      <span
                        key={sk}
                        className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-[#00CEC9]/15 text-[#008E8A]"
                      >
                        {sk}
                      </span>
                    ))}
                  </div>
                )}

                <textarea
                  rows={6}
                  value={textVal}
                  onChange={(e) =>
                    setEditedProposals((prev) => ({ ...prev, [bid.id]: e.target.value }))
                  }
                  className="w-full rounded-xl border border-[#E2E8F0] dark:border-slate-700 bg-[#F8F7FF] dark:bg-[#171525] p-3 text-xs leading-relaxed font-sans"
                />

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      void navigator.clipboard.writeText(textVal);
                      pushToast("Proposal copied to clipboard.", "success");
                    }}
                    className="inline-flex items-center gap-1.5 rounded-full border border-[#6C5CE7]/40 text-[#6C5CE7] px-4 py-1.5 text-xs font-semibold hover:bg-[#F3F0FF]"
                  >
                    <Copy className="h-3.5 w-3.5" />
                    <span>Copy Proposal</span>
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      patchMutation.mutate({
                        bidId: bid.id,
                        proposal_text: textVal,
                        status: "SUBMITTED",
                      })
                    }
                    className="inline-flex items-center gap-1.5 rounded-full bg-[#00B894] hover:bg-[#00A383] text-white px-4 py-1.5 text-xs font-semibold"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    <span>Save &amp; Mark Submitted</span>
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
