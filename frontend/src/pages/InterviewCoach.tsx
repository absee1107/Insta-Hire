import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import {
  Activity,
  Award,
  Download,
  Mic,
  MicOff,
  Play,
  Send,
  Sparkles,
} from "lucide-react";
import { EmptyState } from "../components/EmptyState";
import { api, downloadProtectedFile } from "../api/client";
import { useToast } from "../hooks/useToast";

interface SpeechRecognitionResultLike {
  [index: number]: { transcript: string };
}

interface SpeechRecognitionEventLike {
  results: ArrayLike<SpeechRecognitionResultLike>;
}

interface SpeechRecognitionLike {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((ev: SpeechRecognitionEventLike) => void) | null;
  start: () => void;
  stop: () => void;
}

export function InterviewCoach() {
  const [searchParams] = useSearchParams();
  const initialJobId = searchParams.get("jobId");
  const queryClient = useQueryClient();
  const { pushToast } = useToast();

  const [jobIdInput, setJobIdInput] = useState(initialJobId || "");
  const [activeSessionId, setActiveSessionId] = useState<number | null>(null);
  const [answerText, setAnswerText] = useState("");
  const [longPauses, setLongPauses] = useState(0);
  const [recording, setRecording] = useState(false);
  const [recordStartMs, setRecordStartMs] = useState<number | null>(null);
  const [recordedBlob, setRecordedBlob] = useState<Blob | null>(null);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<BlobPart[]>([]);
  const speechRef = useRef<SpeechRecognitionLike | null>(null);

  const sessionsQuery = useQuery({
    queryKey: ["learning-interviews"],
    queryFn: api.listInterviews,
  });

  const heatmapQuery = useQuery({
    queryKey: ["learning-heatmap"],
    queryFn: () => api.getHeatmap(30),
  });

  useEffect(() => {
    if (activeSessionId === null && sessionsQuery.data && sessionsQuery.data.length > 0) {
      setActiveSessionId(sessionsQuery.data[0].id);
    }
  }, [activeSessionId, sessionsQuery.data]);

  const activeSessionQuery = useQuery({
    queryKey: ["learning-interview", activeSessionId],
    queryFn: () => api.getInterview(activeSessionId!),
    enabled: activeSessionId !== null,
  });

  const startMutation = useMutation({
    mutationFn: () => {
      const parsed = Number(jobIdInput);
      return api.startInterview(Number.isFinite(parsed) && parsed > 0 ? parsed : null);
    },
    onSuccess: (sess) => {
      setActiveSessionId(sess.id);
      pushToast(`Mock Interview Session #${sess.id} started.`, "success");
      void queryClient.invalidateQueries({ queryKey: ["learning-interviews"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const turnMutation = useMutation({
    mutationFn: async () => {
      if (!activeSessionId) throw new Error("Start or select a mock session first.");
      const elapsedSec = recordStartMs ? Math.max(5, (Date.now() - recordStartMs) / 1000) : undefined;
      if (recordedBlob) {
        const form = new FormData();
        form.append("answer_text", answerText);
        if (elapsedSec !== undefined) form.append("audio_duration_sec", String(elapsedSec.toFixed(1)));
        form.append("long_pauses", String(longPauses));
        form.append("audio_file", recordedBlob, `turn_${Date.now()}.webm`);
        return api.submitVoiceTurn(activeSessionId, form);
      }
      return api.submitInterviewTurn(activeSessionId, {
        answer_text: answerText,
        audio_duration_sec: elapsedSec,
        long_pauses: longPauses,
      });
    },
    onSuccess: (sess) => {
      setAnswerText("");
      setRecordedBlob(null);
      setRecordStartMs(null);
      setLongPauses(0);
      queryClient.setQueryData(["learning-interview", sess.id], sess);
      void queryClient.invalidateQueries({ queryKey: ["learning-interviews"] });
      void queryClient.invalidateQueries({ queryKey: ["learning-heatmap"] });
      void queryClient.invalidateQueries({ queryKey: ["learning-flashcards"] });
    },
    onError: (err: Error) => pushToast(err.message, "error"),
  });

  const toggleVoiceRecording = async () => {
    if (recording) {
      setRecording(false);
      mediaRecorderRef.current?.stop();
      speechRef.current?.stop();
      return;
    }

    setRecordedBlob(null);
    setRecordStartMs(Date.now());
    setRecording(true);

    const win = window as unknown as {
      SpeechRecognition?: new () => SpeechRecognitionLike;
      webkitSpeechRecognition?: new () => SpeechRecognitionLike;
    };
    const SpeechCtor = win.SpeechRecognition || win.webkitSpeechRecognition;
    if (SpeechCtor) {
      try {
        const rec = new SpeechCtor();
        rec.continuous = true;
        rec.interimResults = true;
        rec.lang = "en-IN";
        rec.onresult = (ev: SpeechRecognitionEventLike) => {
          const parts: string[] = [];
          for (let i = 0; i < ev.results.length; i++) {
            parts.push(ev.results[i][0].transcript);
          }
          setAnswerText(parts.join(" ").trim());
        };
        rec.start();
        speechRef.current = rec;
      } catch {
        // Fallback to manual text input with voice duration timer
      }
    }

    if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        const mr = new MediaRecorder(stream);
        chunksRef.current = [];
        mr.ondataavailable = (e) => {
          if (e.data.size > 0) chunksRef.current.push(e.data);
        };
        mr.onstop = () => {
          setRecordedBlob(new Blob(chunksRef.current, { type: "audio/webm" }));
          stream.getTracks().forEach((t) => t.stop());
        };
        mr.start();
        mediaRecorderRef.current = mr;
      } catch {
        // Microphone denied/unavailable: timer remains active for delivery scoring
      }
    }
  };

  const sess = activeSessionQuery.data;
  const bandClasses: Record<string, string> = {
    green: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300",
    yellow: "bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300",
    red: "bg-red-100 text-red-800 dark:bg-red-950/60 dark:text-red-300",
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold tracking-tight">Interview Coach &amp; Voice Practice</h2>
          <p className="text-sm text-slate-500">
            Tasks 11, 12 &amp; 17: Multi-turn mock interviews, adaptive follow-ups, voice delivery WPM/fillers, and 30-day weakness heatmap.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            type="number"
            value={jobIdInput}
            onChange={(e) => setJobIdInput(e.target.value)}
            placeholder="Job ID (optional)"
            className="w-36 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm"
          />
          <button
            type="button"
            onClick={() => startMutation.mutate()}
            disabled={startMutation.isPending}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-600 hover:bg-brand-700 text-white px-4 py-2 text-sm font-semibold"
          >
            <Play className="h-4 w-4" />
            <span>{startMutation.isPending ? "Starting..." : "Start Mock Interview"}</span>
          </button>
        </div>
      </div>

      {/* Task 17 — Weakness Heatmap */}
      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3">
        <div className="flex items-center gap-2 font-semibold text-sm">
          <Activity className="h-4 w-4 text-brand-600" />
          <span>30-Day Topic Weakness Heatmap (Adaptive Practice triggers below 7.0)</span>
        </div>
        {heatmapQuery.data && heatmapQuery.data.length > 0 ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {heatmapQuery.data.map((item) => (
              <div
                key={item.topic}
                className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 space-y-1"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold truncate">{item.topic}</span>
                  <span className={`px-2 py-0.5 rounded text-xs font-bold ${bandClasses[item.band]}`}>
                    {item.avg_score}/10
                  </span>
                </div>
                <p className="text-xs text-slate-500">
                  {item.attempts} attempt(s)
                  {item.needs_practice ? " • Auto-flashcard generated" : ""}
                </p>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-xs text-slate-500">
            No topic scores recorded yet. Complete turns in a mock interview to populate the heatmap.
          </p>
        )}
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        {/* Session History Sidebar */}
        <aside className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-2">
          <h3 className="text-sm font-semibold">Mock Sessions</h3>
          <div className="space-y-1.5 max-h-96 overflow-y-auto">
            {(sessionsQuery.data || []).map((s) => (
              <button
                key={s.id}
                type="button"
                onClick={() => setActiveSessionId(s.id)}
                className={`w-full text-left rounded-lg border px-3 py-2 text-xs transition ${
                  activeSessionId === s.id
                    ? "border-brand-600 bg-brand-50 dark:bg-brand-950/30"
                    : "border-slate-200 dark:border-slate-800 hover:bg-slate-50 dark:hover:bg-slate-800/50"
                }`}
              >
                <div className="flex items-center justify-between font-semibold">
                  <span>Session #{s.id}</span>
                  <span>{s.status}</span>
                </div>
                <p className="text-slate-500 mt-0.5">
                  Score: {s.total_score}/10 • Follow-ups: {s.state.followups_asked}
                </p>
              </button>
            ))}
            {(!sessionsQuery.data || sessionsQuery.data.length === 0) && (
              <p className="text-xs text-slate-500">No sessions yet.</p>
            )}
          </div>
        </aside>

        {/* Active Chat & Voice Delivery Simulator */}
        <section className="lg:col-span-3 jobspot-card p-5 space-y-4">
          {!sess ? (
            <EmptyState
              variant="coach"
              title="Ready for your mock interview?"
              description="Click Start Mock Interview above to launch a 4-round adaptive conversation with live STAR story hints and voice delivery scoring."
              action={
                <button
                  type="button"
                  onClick={() => startMutation.mutate()}
                  className="rounded-full bg-[#6C5CE7] hover:bg-[#5A4BCC] text-white px-5 py-2 text-xs font-semibold shadow-purple"
                >
                  Start First Session
                </button>
              }
            />
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#A29BFE]/20 pb-3">
                <div>
                  <h3 className="font-bold text-sm text-[#2D3436] dark:text-white">
                    Session #{sess.id} — {sess.status}
                  </h3>
                  <p className="text-xs text-[#636E72]">
                    Difficulty: {sess.state.difficulty} • Question {Math.min(sess.state.question_index + 1, sess.state.plan.length)} of {sess.state.plan.length}
                    {sess.delivery_score !== null ? ` • Delivery: ${sess.delivery_score}/10` : ""}
                  </p>
                </div>
                {sess.status === "COMPLETED" && sess.debrief?.docx_path && (
                  <button
                    type="button"
                    onClick={() =>
                      void downloadProtectedFile(
                        `/learning/interviews/${sess.id}/debrief.docx`,
                        `MockDebrief_session_${sess.id}.docx`
                      )
                    }
                    className="inline-flex items-center gap-1.5 rounded-full border border-[#6C5CE7]/40 text-[#6C5CE7] px-3.5 py-1.5 text-xs font-semibold hover:bg-[#F3F0FF]"
                  >
                    <Download className="h-3.5 w-3.5" />
                    <span>Download Debrief DOCX</span>
                  </button>
                )}
              </div>

              <div className="flex flex-col gap-3 max-h-[440px] overflow-y-auto px-1 py-2 bg-[#F3F0FF]/45 dark:bg-[#0F0E17]/60 rounded-2xl p-3">
                {sess.turns.map((t) => {
                  const isUser = t.speaker === "candidate";
                  return (
                    <div
                      key={t.turn}
                      className={`max-w-[85%] rounded-2xl p-3.5 text-sm space-y-2 ${
                        isUser
                          ? "self-end rounded-tr-sm bg-[#6C5CE7] text-white shadow-purple"
                          : "self-start rounded-tl-sm bg-white dark:bg-[#221E38] text-[#2D3436] dark:text-slate-100 border border-[#A29BFE]/25 shadow-soft"
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-semibold opacity-85">
                        <span>
                          {isUser ? "You" : "AI Interviewer"} • {t.round} / {t.topic}
                        </span>
                        {t.is_followup && (
                          <span className="rounded-full bg-[#FDCB6E] text-[#2D3436] px-2 py-0.5 text-[10px]">
                            Adaptive Follow-Up
                          </span>
                        )}
                        {t.combined_score !== undefined && (
                          <span className="rounded-full bg-[#55EFC4] text-[#2D3436] px-2 py-0.5 text-[10px] font-bold">
                            Score: {t.combined_score}/10 (C {t.content_score}
                            {t.delivery_score !== null && t.delivery_score !== undefined
                              ? ` • D ${t.delivery_score}`
                              : ""}
                            )
                          </span>
                        )}
                      </div>
                      <p className="leading-relaxed">{t.question || t.answer_text}</p>

                      {t.suggested_stories && t.suggested_stories.length > 0 && (
                        <div className="text-xs text-[#2D3436] dark:text-slate-200 bg-[#F3F0FF] dark:bg-[#171525] rounded-xl p-2.5 border border-[#A29BFE]/30">
                          <div className="flex items-center gap-1 font-semibold text-[#6C5CE7] dark:text-[#A29BFE] mb-1">
                            <Sparkles className="h-3 w-3" />
                            <span>Matched STAR Story Hint:</span>
                          </div>
                          <p>
                            <strong>{t.suggested_stories[0].title}</strong> (sim {t.suggested_stories[0].similarity})
                            {t.suggested_variant ? ` — Suggested [${t.suggested_variant.label}]: ${t.suggested_variant.text}` : ""}
                          </p>
                        </div>
                      )}

                      {t.coaching_tips && t.coaching_tips.length > 0 && (
                        <div className="text-xs bg-white/15 rounded-xl p-2">
                          <strong>Delivery Metrics:</strong> {t.wpm} wpm • {t.filler_pct}% fillers • {t.long_pauses} pauses — {t.coaching_tips.join(" ")}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>

              {sess.status === "COMPLETED" && sess.debrief ? (
                <div className="rounded-2xl border border-[#55EFC4] bg-[#55EFC4]/15 p-4 space-y-2 text-xs">
                  <div className="flex items-center gap-2 font-bold text-sm text-[#007B5E] dark:text-[#55EFC4]">
                    <Award className="h-4 w-4" />
                    <span>Session Complete — Final Score: {sess.debrief.total_score}/10</span>
                  </div>
                  <p>
                    <strong>Top Strengths:</strong> {(sess.debrief.top_strengths || []).join(" | ")}
                  </p>
                  <p>
                    <strong>Top Gaps:</strong> {(sess.debrief.top_gaps || []).join(" | ")}
                  </p>
                  <p>
                    <strong>Practice Again:</strong> {(sess.debrief.redo_questions || []).join(" | ")}
                  </p>
                </div>
              ) : (
                <div className="space-y-2 border-t border-[#A29BFE]/20 pt-3">
                  <div className="flex items-end gap-2">
                    <textarea
                      rows={2}
                      value={answerText}
                      onChange={(e) => setAnswerText(e.target.value)}
                      placeholder="Reply in the interview chat (include metrics & trade-offs)..."
                      className="flex-1 rounded-2xl bg-[#F8F9FA] dark:bg-[#0F0E17] border border-[#E2E8F0] dark:border-slate-700 p-3 text-sm focus:outline-none focus:border-[#6C5CE7]"
                    />
                    <button
                      type="button"
                      disabled={!answerText.trim() || turnMutation.isPending}
                      onClick={() => turnMutation.mutate()}
                      aria-label="Submit Answer"
                      className="h-11 w-11 rounded-full bg-[#6C5CE7] hover:bg-[#5A4BCC] disabled:opacity-50 text-white flex items-center justify-center shadow-purple shrink-0 transition"
                    >
                      <Send className="h-4 w-4" />
                    </button>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => void toggleVoiceRecording()}
                        className={`inline-flex items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-xs font-semibold ${
                          recording
                            ? "border-[#FF7675] bg-[#FF7675]/15 text-[#C0392B]"
                            : "border-[#6C5CE7]/40 text-[#6C5CE7] dark:text-[#A29BFE]"
                        }`}
                      >
                        {recording ? <MicOff className="h-3.5 w-3.5" /> : <Mic className="h-3.5 w-3.5" />}
                        <span>{recording ? "Stop Voice Capture" : "Record Voice Answer"}</span>
                      </button>
                      <label className="text-xs text-[#636E72] flex items-center gap-1">
                        Long pauses:
                        <input
                          type="number"
                          min={0}
                          value={longPauses}
                          onChange={(e) => setLongPauses(Number(e.target.value) || 0)}
                          className="w-14 rounded-lg border border-[#E2E8F0] dark:border-slate-700 bg-transparent px-1.5 py-0.5 text-xs"
                        />
                      </label>
                      {recordedBlob && <span className="text-xs text-[#00B894] font-semibold">Audio captured</span>}
                    </div>
                    <span className="text-[11px] text-[#636E72]">
                      {turnMutation.isPending ? "Scoring turn..." : "Press the purple arrow to send"}
                    </span>
                  </div>
                </div>
              )}
            </>
          )}
        </section>
      </div>
    </div>
  );
}
