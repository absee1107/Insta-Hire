import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BookOpen,
  Compass,
  Download,
  ExternalLink,
  FileCode2,
  GraduationCap,
  Mic,
  ShieldCheck,
  Upload,
  Volume2,
} from "lucide-react";
import { api, downloadProtectedFile } from "../api/client";
import { EmptyState } from "../components/EmptyState";
import { TrainerAdvancedPanel } from "../components/TrainerAdvancedPanel";
import { useToast } from "../hooks/useToast";
import { InterviewCoach } from "./InterviewCoach";

type TrainerTab = "teach" | "syllabus" | "review" | "mock" | "advanced" | "guide";

export function Trainer() {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();
  const fileRef = useRef<HTMLInputElement | null>(null);

  const [activeTab, setActiveTab] = useState<TrainerTab>("teach");
  const [topic, setTopic] = useState("");
  const [role, setRole] = useState("GenAI Solution Architect / Delivery Manager");
  const [skillLevel, setSkillLevel] = useState("intermediate");
  const [selectedJobId, setSelectedJobId] = useState<string>("");

  const [reviewType, setReviewType] = useState<"code_review" | "jd_document_review">("code_review");
  const [reviewTopic, setReviewTopic] = useState("");
  const [reviewJobId, setReviewJobId] = useState<string>("");
  const [dragActive, setDragActive] = useState(false);

  const jobsQuery = useQuery({
    queryKey: ["trainer-jobs"],
    queryFn: () => api.listJobs({ size: 50 }),
  });
  const packsQuery = useQuery({
    queryKey: ["training-packs"],
    queryFn: api.listTrainingPacks,
  });
  const reviewsQuery = useQuery({
    queryKey: ["training-reviews"],
    queryFn: api.listPracticeReviews,
  });
  const guideQuery = useQuery({
    queryKey: ["training-guide"],
    queryFn: api.getUsageGuide,
  });

  const teachMutation = useMutation({
    mutationFn: () =>
      api.generateTrainingPack({
        topic: topic.trim(),
        role: role.trim(),
        skill_level: skillLevel,
        job_id: selectedJobId ? Number(selectedJobId) : undefined,
      }),
    onSuccess: (pack) => {
      pushToast(`Generated syllabus & practice pack for "${pack.topic}".`, "success");
      setTopic("");
      void queryClient.invalidateQueries({ queryKey: ["training-packs"] });
      setActiveTab("syllabus");
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const reviewMutation = useMutation({
    mutationFn: (file: File) =>
      api.uploadPracticeReview({
        file,
        review_type: reviewType,
        topic: reviewTopic.trim() || undefined,
        job_id: reviewJobId ? Number(reviewJobId) : undefined,
      }),
    onSuccess: (rev) => {
      pushToast(
        rev.status === "Needs_Manual_Review"
          ? "Flagged Needs_Manual_Review (insufficient content)."
          : `Reviewed ${rev.file_name} — Score: ${rev.score}/100`,
        rev.status === "Needs_Manual_Review" ? "info" : "success"
      );
      void queryClient.invalidateQueries({ queryKey: ["training-reviews"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const handleFile = (file: File | undefined) => {
    if (!file) return;
    reviewMutation.mutate(file);
  };

  const tabs: Array<{ id: TrainerTab; label: string; icon: typeof GraduationCap }> = [
    { id: "teach", label: "Teach Me", icon: GraduationCap },
    { id: "syllabus", label: "Syllabus & Downloads", icon: BookOpen },
    { id: "review", label: "Upload & Review", icon: FileCode2 },
    { id: "mock", label: "Mock Interview", icon: Mic },
    { id: "advanced", label: "Mastery, Labs & Socratic", icon: Compass },
    { id: "guide", label: "How to Use Optimally", icon: ShieldCheck },
  ];

  const jobs = jobsQuery.data?.items ?? [];
  const packs = packsQuery.data ?? [];
  const reviews = reviewsQuery.data ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-2xl font-extrabold tracking-tight text-[#1E1B3A] dark:text-white">
            AI Trainer, Study Coach &amp; Document Reviewer
          </h2>
          <p className="text-sm text-[#6E7191]">
            Educational training workspace — never modifies applications or sends emails.
          </p>
        </div>
      </div>

      {/* Sub-view tab bar */}
      <div className="flex flex-wrap gap-2 bg-white dark:bg-[#171429] border border-[#EBEEF5] dark:border-slate-800 rounded-xl p-1.5 shadow-soft">
        {tabs.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            onClick={() => setActiveTab(id)}
            className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
              activeTab === id
                ? "bg-[#40189D] text-white shadow-purple"
                : "text-[#6E7191] hover:bg-[#F4F2FC] hover:text-[#40189D]"
            }`}
          >
            <Icon className="h-3.5 w-3.5" />
            <span>{label}</span>
          </button>
        ))}
      </div>

      {/* 1. Teach Me */}
      {activeTab === "teach" && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!topic.trim()) {
              pushToast("Enter a topic to generate a syllabus.", "error");
              return;
            }
            teachMutation.mutate();
          }}
          className="jobspot-card p-6 space-y-4 max-w-3xl"
        >
          <h3 className="text-base font-bold text-[#1E1B3A] dark:text-white">
            Teacher Mode — Learn Any Topic for Your Target Role
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
            <div>
              <label className="block text-xs font-semibold mb-1">Topic *</label>
              <input
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                placeholder="e.g. RAG Evaluation, Databricks Unity Catalog, Window Functions"
                className="w-full rounded-lg border border-[#EBEEF5] dark:border-slate-700 bg-[#F5F6FB] dark:bg-[#0E0C1A] px-3 py-2 text-sm focus:outline-none focus:border-[#40189D]"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold mb-1">Target Role</label>
              <input
                value={role}
                onChange={(e) => setRole(e.target.value)}
                className="w-full rounded-lg border border-[#EBEEF5] dark:border-slate-700 bg-[#F5F6FB] dark:bg-[#0E0C1A] px-3 py-2 text-sm focus:outline-none focus:border-[#40189D]"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold mb-1">Skill Level</label>
              <select
                value={skillLevel}
                onChange={(e) => setSkillLevel(e.target.value)}
                className="w-full rounded-lg border border-[#EBEEF5] dark:border-slate-700 bg-[#F5F6FB] dark:bg-[#0E0C1A] px-3 py-2 text-sm"
              >
                <option value="beginner">Beginner</option>
                <option value="intermediate">Intermediate</option>
                <option value="advanced">Advanced / Architect</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold mb-1">Tie to Job Description (Optional)</label>
              <select
                value={selectedJobId}
                onChange={(e) => setSelectedJobId(e.target.value)}
                className="w-full rounded-lg border border-[#EBEEF5] dark:border-slate-700 bg-[#F5F6FB] dark:bg-[#0E0C1A] px-3 py-2 text-sm"
              >
                <option value="">Standalone topic (no JD)</option>
                {jobs.map((j) => (
                  <option key={j.id} value={String(j.id)}>
                    {j.company_name} — {j.title}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <button
            type="submit"
            disabled={teachMutation.isPending}
            className="inline-flex items-center gap-2 rounded-lg bg-[#40189D] hover:bg-[#31107E] disabled:opacity-60 text-white px-5 py-2.5 text-sm font-semibold shadow-purple transition"
          >
            <GraduationCap className="h-4 w-4" />
            <span>{teachMutation.isPending ? "Generating Syllabus & DOCX..." : "Generate Syllabus & Practice Pack"}</span>
          </button>
        </form>
      )}

      {/* 2. Syllabus & Downloads */}
      {activeTab === "syllabus" && (
        <div className="space-y-4">
          {packs.length === 0 ? (
            <EmptyState
              variant="study"
              title="No syllabus yet"
              description="No syllabus yet — enter a topic or pick a job in Teach Me to generate one."
              action={
                <button
                  type="button"
                  onClick={() => setActiveTab("teach")}
                  className="rounded-lg bg-[#40189D] text-white px-5 py-2 text-xs font-semibold shadow-purple"
                >
                  Open Teach Me
                </button>
              }
            />
          ) : (
            packs.map((pack) => (
              <article key={pack.id} className="jobspot-card p-6 space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h3 className="text-lg font-bold text-[#1E1B3A] dark:text-white">{pack.topic}</h3>
                    <p className="text-xs text-[#6E7191]">
                      {pack.role} • Level: {pack.skill_level}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        if ("speechSynthesis" in window) {
                          window.speechSynthesis.cancel();
                          const utter = new SpeechSynthesisUtterance(
                            `${pack.topic}. ${pack.content.primer}`
                          );
                          utter.rate = 1.0;
                          window.speechSynthesis.speak(utter);
                          pushToast(`Reading "${pack.topic}" aloud...`, "info");
                        } else {
                          pushToast("Browser text-to-speech not available.", "info");
                        }
                      }}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-[#D9D5EC] bg-white text-[#40189D] px-3 py-1.5 text-xs font-semibold hover:bg-[#F4F2FC]"
                    >
                      <Volume2 className="h-3.5 w-3.5" />
                      <span>Listen</span>
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        void downloadProtectedFile(
                          `/training/download/${pack.id}/syllabus`,
                          `TrainingSyllabus_${pack.topic.replace(/\W+/g, "_")}.docx`
                        ).catch((err: Error) => pushToast(err.message, "error"))
                      }
                      className="inline-flex items-center gap-1.5 rounded-lg bg-[#40189D] hover:bg-[#31107E] text-white px-3.5 py-1.5 text-xs font-semibold shadow-purple"
                    >
                      <Download className="h-3.5 w-3.5" />
                      <span>Download Syllabus</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        if ("speechSynthesis" in window) {
                          window.speechSynthesis.cancel();
                          const utter = new SpeechSynthesisUtterance(
                            `${pack.topic}. ${pack.content.primer}`
                          );
                          utter.rate = 1.0;
                          window.speechSynthesis.speak(utter);
                          pushToast(`Reading "${pack.topic}" aloud...`, "info");
                        } else {
                          pushToast("Browser text-to-speech not available.", "info");
                        }
                      }}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-[#D9D5EC] bg-white text-[#40189D] px-3 py-1.5 text-xs font-semibold hover:bg-[#F4F2FC]"
                    >
                      <Volume2 className="h-3.5 w-3.5" />
                      <span>Listen</span>
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        void downloadProtectedFile(
                          `/training/download/${pack.id}/practice`,
                          `PracticePack_${pack.topic.replace(/\W+/g, "_")}.docx`
                        ).catch((err: Error) => pushToast(err.message, "error"))
                      }
                      className="inline-flex items-center gap-1.5 rounded-lg border border-[#D9D5EC] bg-white text-[#40189D] px-3.5 py-1.5 text-xs font-semibold hover:bg-[#F4F2FC]"
                    >
                      <Download className="h-3.5 w-3.5" />
                      <span>Practice Pack</span>
                    </button>
                  </div>
                </div>
                <p className="text-sm text-[#1E1B3A] dark:text-slate-200 leading-relaxed whitespace-pre-line">
                  {pack.content.primer}
                </p>

                {/* Visual Infographic Flow Diagram */}
                {pack.content.infographic_steps && pack.content.infographic_steps.length > 0 && (
                  <div className="rounded-xl bg-[#F5F6FB] dark:bg-[#0E0C1A] border border-[#EBEEF5] dark:border-slate-800 p-4 space-y-3">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-xs font-extrabold uppercase tracking-wider text-[#40189D]">
                        Visual Architecture Infographic — {pack.topic}
                      </p>
                      <span className="text-[10px] font-semibold text-[#6E7191]">
                        Conceptual Pipeline
                      </span>
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2.5">
                      {pack.content.infographic_steps.map((st, idx) => (
                        <div
                          key={st.step}
                          style={{ borderTopColor: st.color || "#40189D" }}
                          className="relative rounded-xl bg-white dark:bg-[#171429] border border-[#EBEEF5] dark:border-slate-700 border-t-4 p-3 shadow-soft space-y-1"
                        >
                          <span
                            style={{ backgroundColor: st.color || "#40189D" }}
                            className="inline-flex h-6 px-2 items-center justify-center rounded-full text-[10px] font-extrabold text-white"
                          >
                            {st.step}
                          </span>
                          <p className="text-xs font-bold text-[#1E1B3A] dark:text-white">
                            {st.title}
                          </p>
                          <p className="text-[11px] text-[#6E7191] dark:text-slate-400 leading-snug">
                            {st.detail}
                          </p>
                          {idx < pack.content.infographic_steps!.length - 1 && (
                            <span
                              aria-hidden="true"
                              className="hidden lg:flex absolute -right-2.5 top-1/2 -translate-y-1/2 z-10 h-5 w-5 rounded-full bg-white border border-[#D9D5EC] text-[#40189D] items-center justify-center text-[11px] font-bold shadow-sm"
                            >
                              →
                            </span>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Comparison Matrix Table */}
                {pack.content.comparison_table && pack.content.comparison_table.rows?.length > 0 && (
                  <div className="space-y-2">
                    <p className="text-xs font-extrabold uppercase tracking-wider text-[#40189D]">
                      {pack.content.comparison_table.title}
                    </p>
                    <div className="overflow-x-auto rounded-xl border border-[#EBEEF5] dark:border-slate-800">
                      <table className="w-full text-left text-xs">
                        <thead className="bg-[#40189D] text-white">
                          <tr>
                            {pack.content.comparison_table.headers.map((h) => (
                              <th key={h} className="px-3 py-2 font-semibold whitespace-nowrap">
                                {h}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-[#EBEEF5] dark:divide-slate-800 bg-white dark:bg-[#171429]">
                          {pack.content.comparison_table.rows.map((row, ri) => (
                            <tr key={ri} className="hover:bg-[#F5F6FB]/70 dark:hover:bg-[#221E38]">
                              {row.map((cell, ci) => (
                                <td key={ci} className="px-3 py-2 align-top text-[#1E1B3A] dark:text-slate-200">
                                  {ci === 0 ? <strong>{cell}</strong> : cell}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                {/* Worked Code & Numeric Examples */}
                {pack.content.examples && pack.content.examples.length > 0 && (
                  <div className="space-y-3">
                    <p className="text-xs font-extrabold uppercase tracking-wider text-[#40189D]">
                      Worked Examples &amp; Walkthroughs
                    </p>
                    <div className="grid grid-cols-1 gap-3">
                      {pack.content.examples.map((ex, idx) => (
                        <div
                          key={idx}
                          className="rounded-xl overflow-hidden border border-[#EBEEF5] dark:border-slate-800"
                        >
                          <div className="bg-[#2D0E75] text-white px-4 py-2 text-xs font-semibold flex items-center justify-between">
                            <span>{ex.title}</span>
                            <span className="uppercase text-[10px] text-white/70">{ex.language}</span>
                          </div>
                          <pre className="bg-[#120F22] text-[#E6E1FF] p-4 text-xs overflow-x-auto leading-relaxed">
                            <code>{ex.code}</code>
                          </pre>
                          {ex.explanation && (
                            <p className="bg-[#F4F2FC] dark:bg-[#1E1932] px-4 py-2 text-[11px] text-[#4B445C] dark:text-slate-300">
                              <strong>Key takeaway:</strong> {ex.explanation}
                            </p>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Common Pitfalls */}
                {pack.content.pitfalls && pack.content.pitfalls.length > 0 && (
                  <div className="rounded-xl bg-[#FFF8E7] dark:bg-[#2A2318] border border-[#FDCB6E]/60 p-4 space-y-1.5 text-xs">
                    <p className="font-bold text-[#92400E] dark:text-amber-300">
                      Common Pitfalls &amp; Interview Gotchas
                    </p>
                    {pack.content.pitfalls.map((pf, i) => (
                      <p key={i} className="text-[#5C3A06] dark:text-amber-100">• {pf}</p>
                    ))}
                  </div>
                )}

                {/* Interview Q&A Bank */}
                {pack.content.qa_list && pack.content.qa_list.length > 0 && (
                  <details open className="rounded-xl border border-[#EBEEF5] dark:border-slate-800 p-4 space-y-2">
                    <summary className="cursor-pointer text-xs font-extrabold uppercase tracking-wider text-[#40189D]">
                      Interview Questions &amp; Model Answers ({pack.content.qa_list.length})
                    </summary>
                    <div className="space-y-2.5 pt-2 text-xs">
                      {pack.content.qa_list.map((qa, i) => (
                        <div key={i} className="rounded-lg bg-[#F5F6FB] dark:bg-[#0E0C1A] p-3 space-y-1">
                          <div className="flex items-center gap-2">
                            <span
                              className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                                qa.difficulty === "Easy"
                                  ? "bg-[#DCFCE7] text-[#15803D]"
                                  : qa.difficulty === "Hard"
                                    ? "bg-[#E8E3FA] text-[#40189D]"
                                    : "bg-[#E0F2FE] text-[#0369A1]"
                              }`}
                            >
                              {qa.difficulty}
                            </span>
                            <p className="font-bold text-[#1E1B3A] dark:text-white">{qa.question}</p>
                          </div>
                          <p className="text-[#4B445C] dark:text-slate-300 leading-relaxed">
                            {qa.model_answer}
                          </p>
                        </div>
                      ))}
                    </div>
                  </details>
                )}

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
                  <div className="rounded-xl bg-[#F5F6FB] dark:bg-[#0E0C1A] p-4 space-y-1.5">
                    <p className="font-bold text-[#40189D]">4-Week Syllabus</p>
                    {pack.content.syllabus.map((w) => (
                      <p key={w.week}>
                        <strong>W{w.week}:</strong> {w.theme} — {w.outcome}
                      </p>
                    ))}
                  </div>
                  <div className="rounded-xl bg-[#F5F6FB] dark:bg-[#0E0C1A] p-4 space-y-2">
                    <p className="font-bold text-[#40189D]">Visual References &amp; Official Diagrams</p>
                    <div className="space-y-1.5">
                      {pack.resources.map((r) => (
                        <a
                          key={r.url}
                          href={r.url}
                          target="_blank"
                          rel="noreferrer"
                          className="flex items-center justify-between gap-2 rounded-lg bg-white dark:bg-[#171429] border border-[#EBEEF5] px-3 py-2 text-[#40189D] hover:border-[#40189D] transition"
                        >
                          <span className="font-semibold truncate">{r.title}</span>
                          <span className="inline-flex items-center gap-1 shrink-0 text-[10px] text-[#45A5FF]">
                            {r.kind || "Docs"}
                            <ExternalLink className="h-3 w-3" />
                          </span>
                        </a>
                      ))}
                    </div>
                  </div>
                </div>
              </article>
            ))
          )}
        </div>
      )}

      {/* 3. Upload & Review */}
      {activeTab === "review" && (
        <div className="space-y-5">
          <div className="jobspot-card p-6 space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
              <div>
                <label className="block font-semibold mb-1">Review Mode</label>
                <select
                  value={reviewType}
                  onChange={(e) => setReviewType(e.target.value as typeof reviewType)}
                  className="w-full rounded-lg border border-[#EBEEF5] bg-[#F5F6FB] px-3 py-2"
                >
                  <option value="code_review">Code / SQL / Practice Review</option>
                  <option value="jd_document_review">JD Document / Notes Review</option>
                </select>
              </div>
              <div>
                <label className="block font-semibold mb-1">Topic (Optional)</label>
                <input
                  value={reviewTopic}
                  onChange={(e) => setReviewTopic(e.target.value)}
                  placeholder="e.g. PySpark ETL, RAG"
                  className="w-full rounded-lg border border-[#EBEEF5] bg-[#F5F6FB] px-3 py-2"
                />
              </div>
              <div>
                <label className="block font-semibold mb-1">Target JD (Optional)</label>
                <select
                  value={reviewJobId}
                  onChange={(e) => setReviewJobId(e.target.value)}
                  className="w-full rounded-lg border border-[#EBEEF5] bg-[#F5F6FB] px-3 py-2"
                >
                  <option value="">No specific JD</option>
                  {jobs.map((j) => (
                    <option key={j.id} value={String(j.id)}>
                      {j.company_name} — {j.title}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragActive(true);
              }}
              onDragLeave={() => setDragActive(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragActive(false);
                handleFile(e.dataTransfer.files?.[0]);
              }}
              className={`rounded-xl border-2 border-dashed p-8 text-center transition ${
                dragActive
                  ? "border-[#40189D] bg-[#F4F2FC]"
                  : "border-[#D9D5EC] bg-[#F5F6FB] dark:bg-[#0E0C1A]"
              }`}
            >
              <input
                ref={fileRef}
                type="file"
                accept=".py,.sql,.ipynb,.txt,.docx,.pdf,.csv,.json"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  e.target.value = "";
                  handleFile(f);
                }}
              />
              <Upload className="h-7 w-7 mx-auto text-[#40189D] mb-2" />
              <p className="text-sm font-semibold text-[#1E1B3A] dark:text-white">
                Drag &amp; drop practice code or prep document here
              </p>
              <p className="text-xs text-[#6E7191] mt-1">
                Supported: .py, .sql, .ipynb, .txt, .docx, .pdf, .csv, .json
              </p>
              <button
                type="button"
                disabled={reviewMutation.isPending}
                onClick={() => fileRef.current?.click()}
                className="mt-4 rounded-lg bg-[#40189D] hover:bg-[#31107E] text-white px-5 py-2 text-xs font-semibold shadow-purple disabled:opacity-60"
              >
                {reviewMutation.isPending ? "Evaluating..." : "Choose File & Evaluate"}
              </button>
            </div>
          </div>

          {reviews.length === 0 ? (
            <EmptyState
              variant="coach"
              title="No practice files uploaded"
              description="No practice files uploaded — upload code/notes to get feedback."
            />
          ) : (
            <div className="space-y-4">
              {reviews.map((rev) => (
                <article key={rev.id} className="jobspot-card p-5 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h4 className="font-bold text-sm text-[#1E1B3A] dark:text-white">
                        {rev.file_name} ({rev.review_type.replace(/_/g, " ")})
                      </h4>
                      <p className="text-xs text-[#6E7191]">{rev.findings.summary}</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <span
                        className={`rounded-full px-3 py-1 text-xs font-bold ${
                          rev.status === "Needs_Manual_Review"
                            ? "bg-[#FEF3C7] text-[#92400E]"
                            : rev.score >= 80
                              ? "bg-[#DCFCE7] text-[#15803D]"
                              : "bg-[#E8E3FA] text-[#40189D]"
                        }`}
                      >
                        {rev.status === "Needs_Manual_Review" ? "Needs Manual Review" : `${rev.score}/100`}
                      </span>
                      <button
                        type="button"
                        onClick={() =>
                          void downloadProtectedFile(
                            `/training/reviews/${rev.id}/download`,
                            `CodeReview_${rev.file_name}.docx`
                          ).catch((err: Error) => pushToast(err.message, "error"))
                        }
                        className="inline-flex items-center gap-1 rounded-lg border border-[#D9D5EC] px-3 py-1 text-xs font-semibold text-[#40189D] hover:bg-[#F4F2FC]"
                      >
                        <Download className="h-3.5 w-3.5" />
                        <span>DOCX</span>
                      </button>
                    </div>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                    {rev.findings.correctness.length > 0 && (
                      <div className="rounded-lg bg-[#F5F6FB] p-3 space-y-1">
                        <p className="font-bold text-[#40189D]">Correctness / Logic</p>
                        {rev.findings.correctness.map((x, i) => <p key={i}>• {x}</p>)}
                      </div>
                    )}
                    {rev.findings.missing_keywords.length > 0 && (
                      <div className="rounded-lg bg-[#FFF8E7] p-3 space-y-1">
                        <p className="font-bold text-[#92400E]">Missing JD Keywords</p>
                        <p>{rev.findings.missing_keywords.join(", ")}</p>
                      </div>
                    )}
                    {rev.findings.improvement_actions.length > 0 && (
                      <div className="rounded-lg bg-[#F5F6FB] p-3 space-y-1 md:col-span-2">
                        <p className="font-bold text-[#1AC973]">Top Improvement Actions</p>
                        {rev.findings.improvement_actions.map((x, i) => <p key={i}>• {x}</p>)}
                      </div>
                    )}
                  </div>
                </article>
              ))}
            </div>
          )}
        </div>
      )}

      {/* 4. Mock Interview (reuses adaptive InterviewCoach!) */}
      {activeTab === "mock" && <InterviewCoach />}

      {/* 4.5 Task 34 Advanced Teacher Modules */}
      {activeTab === "advanced" && <TrainerAdvancedPanel />}

      {/* 5. How to Use Optimally */}
      {activeTab === "guide" && (
        <div className="space-y-4 max-w-4xl">
          <div className="jobspot-card p-6 space-y-4">
            <div className="flex items-center gap-2 text-[#40189D]">
              <ShieldCheck className="h-5 w-5" />
              <h3 className="text-lg font-extrabold">
                {guideQuery.data?.title || "Best Optimum Way to Use JobPilot"}
              </h3>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
              {(guideQuery.data?.phases ?? []).map((p) => (
                <div key={p.phase} className="rounded-xl bg-[#F5F6FB] dark:bg-[#0E0C1A] border border-[#EBEEF5] p-4 space-y-2">
                  <p className="font-bold text-sm text-[#40189D]">{p.phase}</p>
                  <ul className="space-y-1 text-[#1E1B3A] dark:text-slate-300">
                    {p.steps.map((s, idx) => (
                      <li key={idx}>• {s}</li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
            <div className="rounded-xl bg-[#F4F2FC] border border-[#D9D5EC] p-4 text-xs space-y-1">
              <p className="font-bold text-[#40189D]">Non-Negotiable Rules</p>
              {(guideQuery.data?.rules ?? []).map((r, i) => (
                <p key={i}>• {r}</p>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
