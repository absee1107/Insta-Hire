import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import {
  BookOpen,
  Building2,
  CalendarCheck,
  Check,
  Download,
  ExternalLink,
  Layers,
  RotateCcw,
} from "lucide-react";
import { EmptyState } from "../components/EmptyState";
import { api, downloadProtectedFile } from "../api/client";
import { useToast } from "../hooks/useToast";

type TabKey = "study" | "flashcards" | "playbooks" | "curriculum";

export function LearningHub() {
  const [searchParams] = useSearchParams();
  const initialCompany = searchParams.get("company") || "";
  const initialJobId = searchParams.get("jobId") || "";
  const initialTab = (searchParams.get("tab") as TabKey) || "study";

  const queryClient = useQueryClient();
  const { pushToast } = useToast();
  const [tab, setTab] = useState<TabKey>(initialTab);
  const [skillInput, setSkillInput] = useState("RAG");
  const [jobIdInput, setJobIdInput] = useState(initialJobId);
  const [companyInput, setCompanyInput] = useState(initialCompany);
  const [flippedCardId, setFlippedCardId] = useState<number | null>(null);
  const [openQuizWeekId, setOpenQuizWeekId] = useState<number | null>(null);

  const studyPacksQuery = useQuery({
    queryKey: ["learning-study-packs"],
    queryFn: api.listStudyPacks,
  });

  const dueCardsQuery = useQuery({
    queryKey: ["learning-flashcards"],
    queryFn: api.listDueFlashcards,
  });

  const playbooksQuery = useQuery({
    queryKey: ["learning-playbooks"],
    queryFn: api.listPlaybooks,
  });

  const curriculumQuery = useQuery({
    queryKey: ["learning-curriculum"],
    queryFn: api.listCurriculum,
  });

  const genStudyMutation = useMutation({
    mutationFn: () => {
      const parsed = Number(jobIdInput);
      return api.generateStudyPack(skillInput, Number.isFinite(parsed) && parsed > 0 ? parsed : null);
    },
    onSuccess: (pack) => {
      pushToast(`Study Pack generated for ${pack.skill}.`, "success");
      void queryClient.invalidateQueries({ queryKey: ["learning-study-packs"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const packStatusMutation = useMutation({
    mutationFn: ({ id, status }: { id: number; status: "Started" | "Completed" | "Practiced" }) =>
      api.updateStudyPackStatus(id, status),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["learning-study-packs"] }),
  });

  const genCardsMutation = useMutation({
    mutationFn: () => {
      const parsed = Number(jobIdInput);
      if (!Number.isFinite(parsed) || parsed <= 0) throw new Error("Enter a valid numeric Job ID.");
      return api.generateFlashcards(parsed);
    },
    onSuccess: (cards) => {
      pushToast(`Created ${cards.length} spaced-repetition flashcards.`, "success");
      void queryClient.invalidateQueries({ queryKey: ["learning-flashcards"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const reviewCardMutation = useMutation({
    mutationFn: ({ cardId, rating }: { cardId: number; rating: "again" | "hard" | "good" | "easy" }) =>
      api.reviewFlashcard(cardId, rating),
    onSuccess: () => {
      setFlippedCardId(null);
      void queryClient.invalidateQueries({ queryKey: ["learning-flashcards"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const genPlaybookMutation = useMutation({
    mutationFn: () => {
      if (!companyInput.trim()) throw new Error("Enter a company name.");
      const parsed = Number(jobIdInput);
      return api.generatePlaybook(companyInput.trim(), Number.isFinite(parsed) && parsed > 0 ? parsed : null);
    },
    onSuccess: (pb) => {
      pushToast(`Generated interview playbook for ${pb.company}.`, "success");
      void queryClient.invalidateQueries({ queryKey: ["learning-playbooks"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const genCurriculumMutation = useMutation({
    mutationFn: api.generateCurriculum,
    onSuccess: (weeks) => {
      pushToast(`Generated ${weeks.length}-week upskilling curriculum roadmap.`, "success");
      void queryClient.invalidateQueries({ queryKey: ["learning-curriculum"] });
      void queryClient.invalidateQueries({ queryKey: ["learning-study-packs"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const updateWeekMutation = useMutation({
    mutationFn: ({ id, status }: { id: number; status: "Pending" | "Done" | "Partial" | "Skipped" }) =>
      api.updateCurriculumWeek(id, status),
    onSuccess: (_weeks, vars) => {
      if (vars.status === "Skipped") {
        pushToast("Week marked Skipped — next pending week auto-rebalanced.", "info");
      }
      void queryClient.invalidateQueries({ queryKey: ["learning-curriculum"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const dueCards = dueCardsQuery.data || [];
  const activeCard = dueCards[0] || null;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold tracking-tight">Learning Hub &amp; Curriculum</h2>
        <p className="text-sm text-slate-500">
          Tasks 14, 15, 16 &amp; 20: Per-JD Study Packs, SM-2 Flashcards, Company Interview Playbooks, and 12-Week Curriculum Roadmap.
        </p>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-200 dark:border-slate-800 pb-2">
        {[
          { key: "study" as TabKey, label: "Study Packs", icon: BookOpen },
          { key: "flashcards" as TabKey, label: `SM-2 Flashcards (${dueCards.length})`, icon: Layers },
          { key: "playbooks" as TabKey, label: "Company Playbooks", icon: Building2 },
          { key: "curriculum" as TabKey, label: "12-Week Curriculum", icon: CalendarCheck },
        ].map(({ key, label, icon: Icon }) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-sm font-semibold transition ${
              tab === key
                ? "bg-brand-600 text-white"
                : "text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
            }`}
          >
            <Icon className="h-4 w-4" />
            <span>{label}</span>
          </button>
        ))}
      </div>

      {/* TAB 1: Study Packs */}
      {tab === "study" && (
        <div className="space-y-4">
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 flex flex-wrap gap-2 items-center">
            <input
              type="text"
              value={skillInput}
              onChange={(e) => setSkillInput(e.target.value)}
              placeholder="Gap skill (e.g. RAG, LangGraph, Delta Lake)"
              className="flex-1 min-w-[200px] rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm"
            />
            <input
              type="number"
              value={jobIdInput}
              onChange={(e) => setJobIdInput(e.target.value)}
              placeholder="Job ID (optional)"
              className="w-36 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm"
            />
            <button
              type="button"
              onClick={() => genStudyMutation.mutate()}
              disabled={genStudyMutation.isPending}
              className="rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-4 py-1.5 text-sm font-semibold"
            >
              {genStudyMutation.isPending ? "Generating..." : "Generate Study Pack"}
            </button>
          </div>

          <div className="space-y-4">
            {(studyPacksQuery.data || []).length === 0 && (
              <EmptyState
                variant="study"
                title="No Study Packs generated yet"
                description="Enter a gap skill like RAG, LangGraph, or Delta Lake above to create a primer, 3 patterns, 5 Q&As, and a 1-hour hands-on lab."
              />
            )}
            {(studyPacksQuery.data || []).map((pack) => {
              const progressPct =
                pack.status === "Practiced" ? 100 : pack.status === "Completed" ? 75 : 35;
              return (
              <article
                key={pack.id}
                className="jobspot-card p-5 space-y-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="font-bold text-base text-[#2D3436] dark:text-white">{pack.skill}</h3>
                    <p className="text-[11px] font-semibold text-[#6C5CE7]">
                      {progressPct}% complete ({pack.status})
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <select
                      aria-label={`Status for ${pack.skill}`}
                      value={pack.status}
                      onChange={(e) =>
                        packStatusMutation.mutate({
                          id: pack.id,
                          status: e.target.value as "Started" | "Completed" | "Practiced",
                        })
                      }
                      className="rounded-xl border border-[#E2E8F0] dark:border-slate-700 bg-transparent px-2.5 py-1 text-xs"
                    >
                      <option value="Started">Started</option>
                      <option value="Completed">Completed</option>
                      <option value="Practiced">Practiced</option>
                    </select>
                    <button
                      type="button"
                      onClick={() =>
                        void downloadProtectedFile(`/learning/study-packs/${pack.id}/docx`, `StudyPack_${pack.skill}.docx`)
                      }
                      className="inline-flex items-center gap-1 rounded-full border border-[#6C5CE7]/40 text-[#6C5CE7] px-3 py-1 text-xs font-semibold"
                    >
                      <Download className="h-3.5 w-3.5" />
                      <span>DOCX</span>
                    </button>
                  </div>
                </div>
                <div className="h-2 w-full rounded-full bg-[#F3F0FF] dark:bg-[#221E38] overflow-hidden">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-[#6C5CE7] to-[#00CEC9] transition-all duration-300"
                    style={{ width: `${progressPct}%` }}
                  />
                </div>
                <p className="text-xs text-[#636E72] dark:text-slate-300">{pack.content.primer}</p>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                  <div>
                    <p className="font-semibold mb-1">3 Architecture Patterns</p>
                    <ul className="list-disc pl-4 space-y-1">
                      {(pack.content.patterns || []).map((p, idx) => (
                        <li key={idx}>{p}</li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <p className="font-semibold mb-1">1-Hour Mini-Exercise</p>
                    <p className="text-[#636E72] dark:text-slate-300">{pack.content.mini_exercise}</p>
                    <p className="font-semibold mt-2 mb-1">Cited Resources</p>
                    <ul className="space-y-1">
                      {(pack.resources || []).map((r, idx) => (
                        <li key={idx} className="flex items-center gap-1">
                          <a href={r.url} target="_blank" rel="noreferrer" className="text-[#6C5CE7] hover:underline inline-flex items-center gap-1">
                            <span>{r.title}</span>
                            <ExternalLink className="h-3 w-3" />
                          </a>
                          <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${r.verified ? "bg-[#55EFC4]/30 text-[#007B5E]" : "bg-[#FDCB6E]/30 text-[#8A5A00]"}`}>
                            {r.verified ? "200 OK" : `Status ${r.http_status ?? "offline"}`}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              </article>
              );
            })}
          </div>
        </div>
      )}

      {/* TAB 2: SM-2 Flashcards */}
      {tab === "flashcards" && (
        <div className="space-y-4">
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 flex flex-wrap gap-2 items-center">
            <input
              type="number"
              value={jobIdInput}
              onChange={(e) => setJobIdInput(e.target.value)}
              placeholder="Job ID to generate cards from"
              className="w-56 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm"
            />
            <button
              type="button"
              onClick={() => genCardsMutation.mutate()}
              disabled={genCardsMutation.isPending}
              className="rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-4 py-1.5 text-sm font-semibold"
            >
              Generate Flashcards for Job
            </button>
          </div>

          {activeCard ? (
            <div className="max-w-2xl mx-auto space-y-4">
              {/* Deck-style 3D Flip Card */}
              <div className="perspective-1000">
                <div
                  role="button"
                  tabIndex={0}
                  onClick={() =>
                    setFlippedCardId(flippedCardId === activeCard.id ? null : activeCard.id)
                  }
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      setFlippedCardId(flippedCardId === activeCard.id ? null : activeCard.id);
                    }
                  }}
                  aria-label="Flip flashcard"
                  className={`relative min-h-[240px] w-full cursor-pointer transition-transform duration-500 preserve-3d ${
                    flippedCardId === activeCard.id ? "rotate-y-180" : ""
                  }`}
                >
                  {/* Front Face */}
                  <div className="absolute inset-0 backface-hidden jobspot-card p-6 flex flex-col justify-between border-t-4 border-t-[#6C5CE7] shadow-purple">
                    <div className="flex items-center justify-between text-xs text-[#636E72]">
                      <span className="rounded-full bg-[#F3F0FF] dark:bg-[#29234A] text-[#6C5CE7] dark:text-[#A29BFE] px-3 py-0.5 font-semibold">
                        {activeCard.source}
                      </span>
                      <span>
                        Ease {activeCard.ease} • Interval {activeCard.interval}d • Reps {activeCard.reps}
                      </span>
                    </div>
                    <p className="text-lg font-bold text-center text-[#2D3436] dark:text-white px-4">
                      {activeCard.front}
                    </p>
                    <p className="text-center text-xs text-[#6C5CE7] font-semibold inline-flex items-center justify-center gap-1.5">
                      <RotateCcw className="h-3.5 w-3.5" />
                      <span>Click card to flip &amp; reveal answer</span>
                    </p>
                  </div>

                  {/* Back Face */}
                  <div className="absolute inset-0 backface-hidden rotate-y-180 rounded-2xl bg-[#6C5CE7] text-white p-6 flex flex-col justify-between shadow-purple-lg">
                    <div className="flex items-center justify-between text-xs text-white/80">
                      <span>Model Answer</span>
                      <span>{activeCard.source}</span>
                    </div>
                    <p className="text-sm sm:text-base font-medium leading-relaxed text-center px-4">
                      {activeCard.back}
                    </p>
                    <p className="text-center text-[11px] text-white/80">
                      Rate recall below to schedule next SM-2 interval
                    </p>
                  </div>
                </div>
              </div>

              {flippedCardId === activeCard.id && (
                <div className="flex flex-wrap items-center justify-center gap-2.5">
                  {(
                    [
                      { r: "again" as const, cls: "bg-[#FF7675]/20 text-[#C0392B] border-[#FF7675]/50" },
                      { r: "hard" as const, cls: "bg-[#FDCB6E]/25 text-[#8A5A00] border-[#FDCB6E]/50" },
                      { r: "good" as const, cls: "bg-[#00CEC9]/20 text-[#008E8A] border-[#00CEC9]/50" },
                      { r: "easy" as const, cls: "bg-[#55EFC4]/30 text-[#007B5E] border-[#55EFC4]/60" },
                    ]
                  ).map(({ r, cls }) => (
                    <button
                      key={r}
                      type="button"
                      onClick={() => reviewCardMutation.mutate({ cardId: activeCard.id, rating: r })}
                      className={`rounded-full border px-5 py-2 text-xs font-bold capitalize transition hover:scale-105 ${cls}`}
                    >
                      {r}
                    </button>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <EmptyState
              variant="congrats"
              title="Congratulations! Daily deck complete"
              description="No flashcards are due right now. Your SM-2 queue (max 15/day) is completely caught up."
            />
          )}
        </div>
      )}

      {/* TAB 3: Company Playbooks */}
      {tab === "playbooks" && (
        <div className="space-y-4">
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 flex flex-wrap gap-2 items-center">
            <input
              type="text"
              value={companyInput}
              onChange={(e) => setCompanyInput(e.target.value)}
              placeholder="Company Name"
              className="flex-1 min-w-[200px] rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm"
            />
            <input
              type="number"
              value={jobIdInput}
              onChange={(e) => setJobIdInput(e.target.value)}
              placeholder="Job ID (optional)"
              className="w-36 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm"
            />
            <button
              type="button"
              onClick={() => genPlaybookMutation.mutate()}
              disabled={genPlaybookMutation.isPending}
              className="rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-4 py-1.5 text-sm font-semibold"
            >
              Generate Company Playbook
            </button>
          </div>

          <div className="space-y-4">
            {(playbooksQuery.data || []).map((pb) => (
              <article
                key={pb.company}
                className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="font-semibold text-base">{pb.company}</h3>
                    <p className="text-xs text-slate-500">
                      {pb.playbook.difficulty_signal} • Focus: {pb.playbook.known_focus_areas.join(", ")}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      void downloadProtectedFile(
                        `/learning/playbooks/${encodeURIComponent(pb.company)}/docx`,
                        `Playbook_${pb.company}.docx`
                      )
                    }
                    className="inline-flex items-center gap-1 rounded border border-slate-300 dark:border-slate-700 px-2.5 py-1 text-xs"
                  >
                    <Download className="h-3.5 w-3.5" />
                    <span>DOCX</span>
                  </button>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                  <div>
                    <p className="font-semibold mb-1">Interview Rounds</p>
                    <ul className="list-disc pl-4 space-y-1">
                      {pb.playbook.rounds.map((r) => (
                        <li key={r.round}>
                          <strong>Round {r.round} ({r.name}):</strong> {r.focus}
                        </li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <p className="font-semibold mb-1">Personalized Gap Probes</p>
                    <ul className="list-disc pl-4 space-y-1">
                      {pb.playbook.personalized_gap_probes.map((gp, idx) => (
                        <li key={idx}>
                          <strong>{gp.gap_skill}:</strong> {gp.likely_probe}
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
                <div className="border-t border-slate-200 dark:border-slate-800 pt-2 text-xs space-y-1">
                  <p className="font-semibold">Claims &amp; Source Verification</p>
                  {pb.playbook.claims.map((c, idx) => (
                    <p key={idx} className="text-slate-600 dark:text-slate-300">
                      • {c.claim} ({c.date}){" "}
                      {c.flag ? (
                        <span className="text-amber-600 font-semibold">[{c.flag}]</span>
                      ) : (
                        <span className="text-emerald-600 font-semibold">[Verified]</span>
                      )}
                    </p>
                  ))}
                </div>
              </article>
            ))}
          </div>
        </div>
      )}

      {/* TAB 4: 12-Week Curriculum Roadmap */}
      {tab === "curriculum" && (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => genCurriculumMutation.mutate()}
              disabled={genCurriculumMutation.isPending}
              className="rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-4 py-2 text-sm font-semibold"
            >
              {genCurriculumMutation.isPending ? "Building..." : "Generate 12-Week Roadmap"}
            </button>
            <button
              type="button"
              onClick={() =>
                void downloadProtectedFile("/learning/curriculum/export.docx", "Curriculum_Roadmap_12_Weeks.docx")
              }
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm font-medium"
            >
              <Download className="h-4 w-4" />
              <span>Export Mentor DOCX</span>
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {(curriculumQuery.data || []).map((w) => (
              <article
                key={w.id}
                className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-2 text-xs"
              >
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-sm font-bold">
                    Week {w.week_no}: {w.theme}
                  </h3>
                  <select
                    aria-label={`Week ${w.week_no} status`}
                    value={w.status}
                    onChange={(e) =>
                      updateWeekMutation.mutate({
                        id: w.id,
                        status: e.target.value as "Pending" | "Done" | "Partial" | "Skipped",
                      })
                    }
                    className="rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2 py-1 text-xs"
                  >
                    <option value="Pending">Pending</option>
                    <option value="Done">Done</option>
                    <option value="Partial">Partial</option>
                    <option value="Skipped">Skipped</option>
                  </select>
                </div>
                <p className="text-slate-600 dark:text-slate-300">
                  <strong>Mini-Project:</strong> {w.project}
                </p>
                <p className="text-brand-600 font-medium">
                  <strong>Cert Target:</strong> {w.cert_suggestion}
                </p>
                <button
                  type="button"
                  onClick={() => setOpenQuizWeekId(openQuizWeekId === w.id ? null : w.id)}
                  className="text-xs font-semibold text-slate-700 dark:text-slate-300 hover:underline"
                >
                  {openQuizWeekId === w.id ? "Hide 3-Question Checkpoint Quiz" : "Show 3-Question Checkpoint Quiz"}
                </button>
                {openQuizWeekId === w.id && (
                  <ul className="space-y-1.5 border-t border-slate-200 dark:border-slate-800 pt-2">
                    {w.quiz.map((q, idx) => (
                      <li key={idx}>
                        <p className="font-semibold">{idx + 1}. {q.question}</p>
                        <p className="text-emerald-700 dark:text-emerald-400 inline-flex items-center gap-1">
                          <Check className="h-3 w-3" />
                          <span>Answer: {q.options[q.answer_index]}</span>
                        </p>
                      </li>
                    ))}
                  </ul>
                )}
              </article>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
