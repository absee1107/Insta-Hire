import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Brain, CheckCircle2, Code2, MessageSquareText, PenLine, Play } from "lucide-react";
import { requestJson } from "../api/client";
import { useToast } from "../hooks/useToast";

interface MasteryBoardItem {
  skill: string;
  category: string;
  prereqs: string[];
  mastery: number;
  status: string;
  unmet_prereqs: string[];
}

interface MasteryPlan {
  next_skill: string | null;
  next_mastery: number | null;
  board: MasteryBoardItem[];
  diagnostic_quiz: Array<{ id: number; question: string; options: string[]; answer_index: number }>;
}

interface LabItem {
  id: number;
  skill: string;
  title: string;
  language: string;
  task_description: string;
  starter_code: string;
  attempts: Array<{ id: number; score: number; status: string; feedback: { summary: string; passed: string[]; failed: string[] } }>;
}

interface SocraticState {
  id: number;
  topic: string;
  turns: Array<{ role: string; text: string }>;
  completed: boolean;
  summary: string;
}

interface WrittenItem {
  id: number;
  question: string;
  answer: string;
  interviewer_mode: string;
  score: number;
  status: string;
  feedback: { summary: string; rubric: Record<string, number>; weak_sentences: string[]; model_answer: string };
}

export function TrainerAdvancedPanel() {
  const qc = useQueryClient();
  const { pushToast } = useToast();
  const [section, setSection] = useState<"mastery" | "labs" | "socratic" | "written">("mastery");

  // Mastery quiz state
  const [quizAnswers, setQuizAnswers] = useState<Record<number, number>>({});

  // Lab state
  const [labSkill, setLabSkill] = useState("SQL");
  const [activeLabCode, setActiveLabCode] = useState<Record<number, string>>({});

  // Socratic state
  const [socTopic, setSocTopic] = useState("RAG");
  const [socSession, setSocSession] = useState<SocraticState | null>(null);
  const [socInput, setSocInput] = useState("");

  // Written answer state
  const [wQuestion, setWQuestion] = useState("Explain how you architect a production RAG pipeline on Azure/GCP.");
  const [wAnswer, setWAnswer] = useState("");
  const [wMode, setWMode] = useState("Strict Technical");

  const masteryQuery = useQuery({
    queryKey: ["trainer-mastery"],
    queryFn: () => requestJson<MasteryPlan>("/training/advanced/mastery"),
  });
  const labsQuery = useQuery({
    queryKey: ["trainer-labs"],
    queryFn: () => requestJson<LabItem[]>("/training/advanced/labs"),
  });
  const modesQuery = useQuery({
    queryKey: ["trainer-modes"],
    queryFn: () => requestJson<{ modes: Record<string, { description: string }> }>("/training/advanced/modes"),
  });
  const writtenQuery = useQuery({
    queryKey: ["trainer-written"],
    queryFn: () => requestJson<WrittenItem[]>("/training/advanced/written-answers"),
  });

  const quizMutation = useMutation({
    mutationFn: () =>
      requestJson<{ skill: string; mastery: number; delta: number; status: string }>("/training/advanced/mastery/quiz", {
        method: "POST",
        body: JSON.stringify({
          skill: masteryQuery.data?.next_skill,
          answers: (masteryQuery.data?.diagnostic_quiz ?? []).map((_, idx) => quizAnswers[idx] ?? -1),
        }),
      }),
    onSuccess: (res) => {
      pushToast(`${res.skill}: ${res.delta >= 0 ? "+" : ""}${res.delta} -> ${res.mastery}% (${res.status})`, "success");
      setQuizAnswers({});
      void qc.invalidateQueries({ queryKey: ["trainer-mastery"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const createLabMutation = useMutation({
    mutationFn: () =>
      requestJson<LabItem>("/training/advanced/labs", {
        method: "POST",
        body: JSON.stringify({ skill: labSkill.trim() || "SQL" }),
      }),
    onSuccess: (lab) => {
      setActiveLabCode((prev) => ({ ...prev, [lab.id]: lab.starter_code }));
      pushToast(`Generated lab: ${lab.title}`, "success");
      void qc.invalidateQueries({ queryKey: ["trainer-labs"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const submitLabMutation = useMutation({
    mutationFn: ({ labId, code }: { labId: number; code: string }) =>
      requestJson<{ score: number; feedback: { summary: string } }>(`/training/advanced/labs/${labId}/submit`, {
        method: "POST",
        body: JSON.stringify({ submitted_text: code }),
      }),
    onSuccess: (res) => {
      pushToast(res.feedback.summary, res.score >= 70 ? "success" : "info");
      void qc.invalidateQueries({ queryKey: ["trainer-labs"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const startSocMutation = useMutation({
    mutationFn: () =>
      requestJson<SocraticState>("/training/advanced/socratic/start", {
        method: "POST",
        body: JSON.stringify({ topic: socTopic.trim() || "RAG" }),
      }),
    onSuccess: (s) => setSocSession(s),
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const turnSocMutation = useMutation({
    mutationFn: () =>
      requestJson<SocraticState>(`/training/advanced/socratic/${socSession!.id}/turn`, {
        method: "POST",
        body: JSON.stringify({ answer: socInput }),
      }),
    onSuccess: (s) => {
      setSocSession(s);
      setSocInput("");
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const writtenMutation = useMutation({
    mutationFn: () =>
      requestJson<WrittenItem>("/training/advanced/written-answers", {
        method: "POST",
        body: JSON.stringify({ question: wQuestion, answer: wAnswer, interviewer_mode: wMode }),
      }),
    onSuccess: (res) => {
      pushToast(res.feedback.summary, res.status === "Needs_Manual_Review" ? "info" : "success");
      setWAnswer("");
      void qc.invalidateQueries({ queryKey: ["trainer-written"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const modeKeys = Object.keys(modesQuery.data?.modes ?? {
    "Strict Technical": {},
    "Friendly Peer": {},
    "Executive Panel": {},
    "Rapid-Fire": {},
    "Case-Study": {},
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap gap-2">
        {[
          { id: "mastery" as const, label: "Adaptive Mastery Path", icon: Brain },
          { id: "labs" as const, label: "Hands-On Lab Sandbox", icon: Code2 },
          { id: "socratic" as const, label: "Socratic Tutor", icon: MessageSquareText },
          { id: "written" as const, label: "Written Grader & Modes", icon: PenLine },
        ].map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            onClick={() => setSection(id)}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
              section === id
                ? "bg-[#40189D] text-white shadow-purple"
                : "bg-white border border-[#EBEEF5] text-[#6E7191] hover:border-[#40189D]"
            }`}
          >
            <Icon className="h-3.5 w-3.5" />
            <span>{label}</span>
          </button>
        ))}
      </div>

      {/* Feature 1: Adaptive Mastery Path */}
      {section === "mastery" && (
        <div className="space-y-4">
          <div className="jobspot-card p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-bold text-sm text-[#1E1B3A] dark:text-white">
                Skills Mastery Graph (Next Recommended: {masteryQuery.data?.next_skill || "All Mastered!"})
              </h3>
              <span className="text-[11px] text-[#6E7191]">+20 correct / −5 wrong • ≥85% = Mastered</span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5 text-xs">
              {(masteryQuery.data?.board ?? []).map((b) => (
                <div key={b.skill} className="rounded-xl bg-[#F5F6FB] dark:bg-[#0E0C1A] border border-[#EBEEF5] p-3 space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold">{b.skill}</span>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                        b.status === "Mastered"
                          ? "bg-[#DCFCE7] text-[#15803D]"
                          : b.status === "Blocked"
                            ? "bg-slate-200 text-slate-600"
                            : "bg-[#E8E3FA] text-[#40189D]"
                      }`}
                    >
                      {b.status}
                    </span>
                  </div>
                  <div className="h-2 rounded-full bg-slate-200 overflow-hidden">
                    <div
                      style={{ width: `${Math.min(100, b.mastery)}%` }}
                      className={`h-full rounded-full ${b.mastery >= 85 ? "bg-[#1AC973]" : b.mastery >= 50 ? "bg-[#45A5FF]" : "bg-[#4E36E2]"}`}
                    />
                  </div>
                  <p className="text-[10px] text-[#6E7191]">
                    {b.mastery}% {b.unmet_prereqs.length > 0 ? `• Needs: ${b.unmet_prereqs.join(", ")}` : `• ${b.category}`}
                  </p>
                </div>
              ))}
            </div>
          </div>

          {masteryQuery.data?.next_skill && masteryQuery.data.diagnostic_quiz.length > 0 && (
            <div className="jobspot-card p-5 space-y-3">
              <h4 className="font-bold text-sm text-[#40189D]">
                5-Question Diagnostic Quiz: {masteryQuery.data.next_skill}
              </h4>
              <div className="space-y-3 text-xs">
                {masteryQuery.data.diagnostic_quiz.map((q, idx) => (
                  <div key={q.id} className="rounded-lg bg-[#F5F6FB] p-3 space-y-1.5">
                    <p className="font-semibold">{idx + 1}. {q.question}</p>
                    {q.options.map((opt, oi) => (
                      <label key={oi} className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="radio"
                          name={`mq-${idx}`}
                          checked={quizAnswers[idx] === oi}
                          onChange={() => setQuizAnswers((prev) => ({ ...prev, [idx]: oi }))}
                          className="accent-[#40189D]"
                        />
                        <span>{opt}</span>
                      </label>
                    ))}
                  </div>
                ))}
              </div>
              <button
                type="button"
                disabled={quizMutation.isPending}
                onClick={() => quizMutation.mutate()}
                className="rounded-lg bg-[#40189D] hover:bg-[#31107E] text-white px-5 py-2 text-xs font-semibold shadow-purple"
              >
                {quizMutation.isPending ? "Scoring..." : "Submit Diagnostic & Update Mastery"}
              </button>
            </div>
          )}
        </div>
      )}

      {/* Feature 2: Hands-On Lab Sandbox */}
      {section === "labs" && (
        <div className="space-y-4">
          <div className="jobspot-card p-5 flex flex-wrap items-center gap-2">
            <input
              value={labSkill}
              onChange={(e) => setLabSkill(e.target.value)}
              placeholder="Skill (e.g. SQL, Python, Tokenization, Databricks)"
              className="flex-1 min-w-[200px] rounded-lg border border-[#EBEEF5] bg-[#F5F6FB] px-3 py-2 text-xs"
            />
            <button
              type="button"
              disabled={createLabMutation.isPending}
              onClick={() => createLabMutation.mutate()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#40189D] text-white px-4 py-2 text-xs font-semibold shadow-purple"
            >
              <Play className="h-3.5 w-3.5" />
              <span>Generate Hands-On Lab</span>
            </button>
          </div>
          {(labsQuery.data ?? []).map((lab) => {
            const codeVal = activeLabCode[lab.id] ?? lab.starter_code;
            const latest = lab.attempts?.[0];
            return (
              <div key={lab.id} className="jobspot-card p-5 space-y-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h4 className="font-bold text-sm">{lab.title}</h4>
                    <p className="text-[#6E7191]">{lab.task_description}</p>
                  </div>
                  <span className="rounded-full bg-[#E8E3FA] text-[#40189D] px-2.5 py-0.5 font-bold uppercase text-[10px]">
                    {lab.language}
                  </span>
                </div>
                <textarea
                  rows={7}
                  value={codeVal}
                  onChange={(e) => setActiveLabCode((prev) => ({ ...prev, [lab.id]: e.target.value }))}
                  className="w-full rounded-lg bg-[#120F22] text-[#E6E1FF] font-mono p-3 text-xs"
                />
                <button
                  type="button"
                  disabled={submitLabMutation.isPending}
                  onClick={() => submitLabMutation.mutate({ labId: lab.id, code: codeVal })}
                  className="rounded-lg bg-[#1AC973] hover:bg-[#15B064] text-white px-4 py-2 text-xs font-semibold"
                >
                  Run Auto-Grader
                </button>
                {latest && (
                  <div className="rounded-lg bg-[#F5F6FB] p-3 space-y-1">
                    <p className="font-bold text-[#40189D] flex items-center gap-1">
                      <CheckCircle2 className="h-3.5 w-3.5" /> {latest.feedback.summary}
                    </p>
                    {latest.feedback.passed?.map((p, i) => <p key={i} className="text-[#15803D]">✓ {p}</p>)}
                    {latest.feedback.failed?.map((f, i) => <p key={i} className="text-[#C0392B]">✗ {f}</p>)}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* Feature 6: Socratic Tutor */}
      {section === "socratic" && (
        <div className="jobspot-card p-5 space-y-4 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <input
              value={socTopic}
              onChange={(e) => setSocTopic(e.target.value)}
              placeholder="Topic (e.g. RAG, Tokenization, Databricks)"
              className="flex-1 min-w-[200px] rounded-lg border border-[#EBEEF5] bg-[#F5F6FB] px-3 py-2"
            />
            <button
              type="button"
              disabled={startSocMutation.isPending}
              onClick={() => startSocMutation.mutate()}
              className="rounded-lg bg-[#40189D] text-white px-4 py-2 font-semibold shadow-purple"
            >
              Start Socratic Session
            </button>
          </div>
          {socSession && (
            <div className="space-y-3">
              <div className="space-y-2 max-h-72 overflow-y-auto">
                {socSession.turns.map((t, i) => (
                  <div
                    key={i}
                    className={`rounded-xl px-3.5 py-2.5 max-w-[85%] ${
                      t.role === "user"
                        ? "ml-auto bg-[#40189D] text-white"
                        : "bg-[#F5F6FB] text-[#1E1B3A]"
                    }`}
                  >
                    {t.text}
                  </div>
                ))}
              </div>
              {!socSession.completed && (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (!socInput.trim()) return;
                    turnSocMutation.mutate();
                  }}
                  className="flex gap-2"
                >
                  <input
                    value={socInput}
                    onChange={(e) => setSocInput(e.target.value)}
                    placeholder="Type your reasoning..."
                    className="flex-1 rounded-lg border border-[#EBEEF5] bg-[#F5F6FB] px-3 py-2"
                  />
                  <button
                    type="submit"
                    disabled={turnSocMutation.isPending}
                    className="rounded-lg bg-[#40189D] text-white px-4 py-2 font-semibold"
                  >
                    Reply
                  </button>
                </form>
              )}
            </div>
          )}
        </div>
      )}

      {/* Features 7 & 8: Written Answer Grader + Interviewer Modes */}
      {section === "written" && (
        <div className="space-y-4 text-xs">
          <div className="jobspot-card p-5 space-y-3">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div className="md:col-span-2">
                <label className="block font-semibold mb-1">Interview Question</label>
                <input
                  value={wQuestion}
                  onChange={(e) => setWQuestion(e.target.value)}
                  className="w-full rounded-lg border border-[#EBEEF5] bg-[#F5F6FB] px-3 py-2"
                />
              </div>
              <div>
                <label className="block font-semibold mb-1">Interviewer Personality Mode</label>
                <select
                  value={wMode}
                  onChange={(e) => setWMode(e.target.value)}
                  className="w-full rounded-lg border border-[#EBEEF5] bg-[#F5F6FB] px-3 py-2"
                >
                  {modeKeys.map((m) => (
                    <option key={m} value={m}>{m}</option>
                  ))}
                </select>
              </div>
            </div>
            <textarea
              rows={5}
              value={wAnswer}
              onChange={(e) => setWAnswer(e.target.value)}
              placeholder="Write your full structured interview answer (4–6+ sentences)..."
              className="w-full rounded-lg border border-[#EBEEF5] bg-[#F5F6FB] p-3"
            />
            <button
              type="button"
              disabled={writtenMutation.isPending}
              onClick={() => writtenMutation.mutate()}
              className="rounded-lg bg-[#40189D] text-white px-5 py-2 font-semibold shadow-purple"
            >
              {writtenMutation.isPending ? "Grading..." : "Grade My Answer"}
            </button>
          </div>
          {(writtenQuery.data ?? []).map((w) => (
            <div key={w.id} className="jobspot-card p-4 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-bold">{w.question}</span>
                <span className="rounded-full bg-[#E8E3FA] text-[#40189D] px-2.5 py-0.5 font-bold">
                  {w.interviewer_mode} • {w.score}/100
                </span>
              </div>
              {w.feedback.rubric && Object.keys(w.feedback.rubric).length > 0 && (
                <div className="flex flex-wrap gap-2">
                  {Object.entries(w.feedback.rubric).map(([k, v]) => (
                    <span key={k} className="rounded bg-[#F5F6FB] px-2 py-0.5 capitalize">
                      {k}: <strong>{v}</strong>
                    </span>
                  ))}
                </div>
              )}
              {w.feedback.weak_sentences?.length > 0 && (
                <div className="rounded-lg bg-[#FFF8E7] p-2.5 text-[#7C4A03]">
                  <strong>Weak areas flagged:</strong> {w.feedback.weak_sentences.join(" | ")}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
