# ROADMAP — job-crawler

Future pathways, organized in horizons. The flex is the engineering standard, not the adjectives.

## v1.x — near-term (hardening)

- **Concurrency.** The Workday crawl is sequential and slow (huge boards × 10/page).
  Add a bounded thread pool (e.g. 5 workers) so a 120-board run finishes in minutes, not
  a quarter-hour. Keep per-host politeness delays.
- **Board-health log.** Emit a sidecar `board-health-<date>.md` listing every `[skip]` with
  its error, so drift (a company switching ATS) is caught instead of ignored.
- **Config externalization.** Move `BOARDS` / `RELATED_BOARDS` / keyword lists into a
  `config.yaml` so non-Python users can edit targets without touching the script.
- **(Retired) CSM note.** Earlier belief that `C_TIER` substring `account manager` excluded
  "Customer Success Manager" was WRONG — verified 2026-07-27: CSM simply matches no
  HOT/WARM/ODD keyword, so it scores 0 like any non-target role. No code change needed.

## v2 — mid-term (coverage)

- **More ATS adapters.** Workday unlocked semis + enterprise. Next: Lever, Greenhouse-
  private, SmartRecruiters, and the Feishu/LLM-specific boards used by Chinese LLM labs
  (DeepSeek, Zhipu, MiniMax, 01.AI) — currently manual-only.
- **De-dup across boards.** LangChain/LangSmith share one Ashby board today; generalize so
  any shared-slug boards collapse to one source instead of double-counting.
- **Digest routing.** Auto-write the daily digest to the right folder with a `warren-`
  prefix so it never collides with sibling pipelines (legal/NOSSCR) in a shared dir.

## long-term — thesis

- **Agentic apply.** The crawl scores; the next horizon is a guarded draft step — generate
  a tailored reach-out per HOT role, held for human send (never auto-apply). The human stays
  the signature.
- **Warm-lead memory.** Fold `WARM-LEADS.md` (personal contacts, handshake intros) into the
  scorer so a HOT board hit auto-cross-references a known warm path.
- **Self-expanding target graph.** Given one KEY company, discover its peers (same ATS,
  same exec moves, same funding round) and propose them as new KEY entries — the crawler
  that argues for its own next meal.

## Contribution ethos

Fork it, run it, break it, ship the fix. Keep it dependency-free and key-free. A board that
doesn't resolve should print a skip, not lie. Pull requests that add a company must state
*why* it belongs — the board list is an argument, not a rolodex.
