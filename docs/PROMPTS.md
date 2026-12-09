# JobPilot Prompts Reference

Versioned agent prompt templates live under `backend/app/agent/prompts/`:

- `system.md` — Master system instructions and non-negotiable rules (`R1`–`R11`). Retains `[[FILL]]` markers in Section 2; candidate profile values are injected at runtime from the `candidate_profile` table.
- `tailor_resume.md` — Instructions for rewriting summary and reordering ledger-verified experience bullets for a target JD.
- `cover_letter.md` — Template T1 instructions (250–350 words, cliché-free, ledger-backed achievements).
- `reply_classify.md` — Inbound email classification rubric (`Interested`, `Interview_Request`, `Info_Request`, `Rejection`, `Auto_Reply`, `Bounce`, `Other`).
