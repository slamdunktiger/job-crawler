> **Author:** Warren Wong (slamdunktiger). Single-file, zero-dependency job-board crawler + scorer. MIT licensed — see [LICENSE](LICENSE).

# job-crawler

A self-contained job-board crawler that pulls live roles from **Greenhouse**, **Ashby**,
and **Workday** boards, scores them against a candidate's actual lanes, and emits a
daily markdown digest ranked HOT / WARM / ODD-FIT — with AE/quota sales and legal/counsel
roles deliberately excluded.

No API keys. No pip installs. `python3 job_scorer.py`. That's the whole install.

## What it does

- Crawls ~120 companies across 4 board types (greenhouse / ashby / workday / html-fallback).
- Scores every open role against HOT (marketing, partnerships, community, product-marketing),
  WARM (ops, program, finance, CRM) and ODD-FIT (property/real-estate at a tech firm) lanes.
- Excludes pure-engineering and AE/quota-sales roles (configurable — see the keyword lists).
- Writes `CORP-CRAWL/daily-<date>.md` and prints a summary.
- `--dry` validates every board without writing a file.

## Run it

```bash
python3 job_scorer.py            # full crawl -> CORP-CRAWL/daily-YYYY-MM-DD.md
python3 job_scorer.py --dry      # validate boards, print digest to stdout only
```

## The board taxonomy (KEY vs RELATED)

Boards live in two lists at the top of `job_scorer.py`:

- `BOARDS` — **KEY accounts**. These are the candidate's priority targets: LLM labs,
  inference/neoclouds, voice, video-gen, coding-agents, legal-AI, support-AI, eval,
  search, HR-AI, automation/iPaaS, payments/fintech, data-cloud, dev-infra, net/infra,
  observability, security, markets, Linux, storage, human-in-loop, robotics/AV, and —
  via the Workday adapter — the semiconductor / DRAM / SOXL universe (NVIDIA, AMD, TSMC,
  ASML, Micron, Samsung Semi, SK Hynix, Intel, Arm, …).
- `RELATED_BOARDS` — 2nd-ring targets. (Currently empty by design: every reachable peer
  was promoted to KEY.)

Each tuple is `(name, kind, slug)` where `kind` is `greenhouse`, `ashby`, `workday`
(slug = full careers URL), or `html` (generic ATS fallback, slug = full careers URL).

## The Workday adapter

Most semiconductor and enterprise firms (NVIDIA, Micron, Intel, AMD, TSMC, ASML, …) do
**not** use Greenhouse/Ashby — they run Workday. Workday exposes a JSON API at
`https://<tenant>.wd<digits>.myworkdayjobs.com/wday/cxs/<tenant>/<board>/jobs` via POST
with `{"limit": N, "offset": M}`. Two gotchas this repo solved:

1. **Page-size cap** — `limit` above ~20 returns HTTP 400. Use `limit: 10` and paginate.
2. **URL extraction** — the public careers URL (e.g. `careers.micron.com`) often isn't the
   Workday host. Resolve the real tenant from the page or use the known `*.myworkdayjobs.com`
   endpoint directly (the `BOARDS` entries above already use the correct Workday URLs).

## Philosophy of Use

This tool exists because the job search is a firehose and the candidate is one person.
The design thesis is **filtering as leverage, not collecting as virtue**:

- **Scoring is the product, not the crawl.** A board with 4,000 roles is noise until a
  scorer collapses it to the 11 that fit. The crawler is commodity; the keyword policy is
  the craft.
- **Exclusion is a feature.** AE/quota sales and counsel/legal roles are hard-excluded.
  Saying no automatically — at machine speed, every day — is worth more than any "apply to
  50 jobs" discipline.
- **Zero-cost as a design constraint, not a compromise.** No API keys, no paid tier, no
  metered dependency. The crawler rotates across free board APIs and degrades gracefully
  (a 404 board prints `[skip]` and the run continues). Local-first, self-healing, free to
  fork and run forever.
- **Targets reflect a thesis, not a list.** The board set encodes a belief — that the
  connective layer between LLMs, payments, and dev-infra is where durable roles live —
  and it is edited like an argument, not a spreadsheet. Add a company, state why.
- **Honesty over polish.** A board that 404s is reported as a skip, not silently dropped.
  A parser that fails is left visible, not papered over.

## ROADMAP

See [ROADMAP.md](ROADMAP.md) for near / mid / long-term pathways and the contribution ethos.

## License

MIT — see [LICENSE](LICENSE).
