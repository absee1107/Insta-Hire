import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Download, Search, Sparkles, Trophy } from "lucide-react";
import { api, downloadProtectedFile } from "../api/client";
import { useToast } from "../hooks/useToast";
import type { StoryMatchItem } from "../types/api";

export function StoryBank() {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();
  const [questionInput, setQuestionInput] = useState("");
  const [matches, setMatches] = useState<StoryMatchItem[]>([]);

  const storiesQuery = useQuery({
    queryKey: ["learning-stories"],
    queryFn: api.listStories,
  });

  const extractMutation = useMutation({
    mutationFn: api.extractStories,
    onSuccess: (created) => {
      pushToast(`Extracted ${created.length} new STAR stories from active resume.`, "success");
      void queryClient.invalidateQueries({ queryKey: ["learning-stories"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const approveMutation = useMutation({
    mutationFn: ({ id, isApproved }: { id: number; isApproved: boolean }) =>
      api.updateStory(id, { is_approved: isApproved }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["learning-stories"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const matchMutation = useMutation({
    mutationFn: () => api.matchStories(questionInput, 3),
    onSuccess: (res) => setMatches(res),
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const rateMutation = useMutation({
    mutationFn: ({ storyId, variantId, score }: { storyId: number; variantId: number; score: number }) =>
      api.rateStoryVariant(storyId, variantId, score),
    onSuccess: () => {
      pushToast("Recorded phrasing variant score.", "success");
      void queryClient.invalidateQueries({ queryKey: ["learning-stories"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold tracking-tight">STAR Story Bank &amp; A/B Phrasing Lab</h2>
          <p className="text-sm text-slate-500">
            Tasks 13 &amp; 18: Extract reusable STAR stories from resume bullets, vector-match to interview questions, and track 3 phrasing variants (win rate after 5 uses).
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => extractMutation.mutate()}
            disabled={extractMutation.isPending}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-4 py-2 text-sm font-semibold"
          >
            <Sparkles className="h-4 w-4" />
            <span>{extractMutation.isPending ? "Extracting..." : "Extract from Resume"}</span>
          </button>
          <button
            type="button"
            onClick={() => void downloadProtectedFile("/learning/stories/export.docx", "Story_Bank.docx")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm font-medium"
          >
            <Download className="h-4 w-4" />
            <span>Export DOCX</span>
          </button>
        </div>
      </div>

      {/* Question -> Story Matcher */}
      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3">
        <h3 className="text-sm font-semibold">Match Interview Question to Story Bank (Cosine Similarity)</h3>
        <div className="flex flex-wrap gap-2">
          <input
            type="text"
            value={questionInput}
            onChange={(e) => setQuestionInput(e.target.value)}
            placeholder="Paste an interview question (e.g., Tell me about migrating SAS pipelines to Databricks)..."
            className="flex-1 min-w-[260px] rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
          />
          <button
            type="button"
            disabled={!questionInput.trim() || matchMutation.isPending}
            onClick={() => matchMutation.mutate()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 dark:bg-slate-700 text-white px-4 py-2 text-xs font-semibold"
          >
            <Search className="h-3.5 w-3.5" />
            <span>Match Top 3</span>
          </button>
        </div>
        {matches.length > 0 && (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 pt-1">
            {matches.map((m) => (
              <div key={m.story_id} className="rounded-lg border border-brand-200 dark:border-brand-900 bg-brand-50/40 dark:bg-brand-950/20 p-3 text-xs space-y-1">
                <div className="font-semibold flex justify-between">
                  <span>{m.title}</span>
                  <span className="text-brand-600">sim {m.similarity}</span>
                </div>
                <p className="text-slate-600 dark:text-slate-300">{m.star.result}</p>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Story List + Variants */}
      <section className="space-y-4">
        {(storiesQuery.data || []).map((st) => (
          <article
            key={st.id}
            className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <h4 className="font-semibold text-base">{st.title}</h4>
                <span className="rounded bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-xs font-semibold">
                  Strength: {st.strength_score}/100
                </span>
                {st.winning_variant && (
                  <span className="inline-flex items-center gap-1 rounded bg-emerald-100 text-emerald-800 px-2 py-0.5 text-xs font-semibold">
                    <Trophy className="h-3 w-3" />
                    Winner: {st.winning_variant}
                  </span>
                )}
              </div>
              <button
                type="button"
                onClick={() => approveMutation.mutate({ id: st.id, isApproved: !st.is_approved })}
                className={`inline-flex items-center gap-1 rounded-lg px-3 py-1 text-xs font-semibold ${
                  st.is_approved
                    ? "bg-emerald-600 text-white"
                    : "border border-slate-300 dark:border-slate-700"
                }`}
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                <span>{st.is_approved ? "Approved" : "Approve Story"}</span>
              </button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-xs">
              <p><strong>Situation:</strong> {st.star.situation}</p>
              <p><strong>Task:</strong> {st.star.task}</p>
              <p><strong>Action:</strong> {st.star.action}</p>
              <p><strong>Result:</strong> {st.star.result}</p>
            </div>

            <div className="border-t border-slate-200 dark:border-slate-800 pt-3 space-y-2">
              <p className="text-xs font-semibold text-slate-500">A/B/C Phrasing Variants (Epsilon-Greedy Bandit)</p>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
                {st.variants.map((v) => (
                  <div
                    key={v.id}
                    className={`rounded-lg border p-2.5 text-xs space-y-1.5 ${
                      st.winning_variant === v.variant_label
                        ? "border-emerald-400 bg-emerald-50/40 dark:bg-emerald-950/20"
                        : "border-slate-200 dark:border-slate-800"
                    }`}
                  >
                    <div className="flex items-center justify-between font-semibold">
                      <span>{v.variant_label}</span>
                      <span>
                        {v.avg_score}/10 ({v.uses} uses)
                      </span>
                    </div>
                    <p className="text-slate-600 dark:text-slate-300">{v.text}</p>
                    <div className="flex gap-1 pt-1">
                      {[7, 8.5, 9.5].map((sc) => (
                        <button
                          key={sc}
                          type="button"
                          onClick={() => rateMutation.mutate({ storyId: st.id, variantId: v.id, score: sc })}
                          className="rounded border border-slate-300 dark:border-slate-700 px-1.5 py-0.5 text-[11px] hover:bg-slate-100 dark:hover:bg-slate-800"
                        >
                          Rate {sc}
                        </button>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </article>
        ))}
        {(!storiesQuery.data || storiesQuery.data.length === 0) && !storiesQuery.isLoading && (
          <p className="text-sm text-slate-500">
            No STAR stories yet. Upload a resume in Resumes and click <strong>Extract from Resume</strong>.
          </p>
        )}
      </section>
    </div>
  );
}
