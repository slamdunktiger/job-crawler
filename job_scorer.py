#!/usr/bin/env python3
"""
Daily job-scorer for Warren's profile.
Pulls LIVE open roles from real job-board APIs (Greenhouse/Ashby) for the
Tier-1 employer set, scores each against Warren's actual profile, and writes
a ranked digest to CORP-CRAWL/daily-<date>.md.

Respectful: 1 API call per company, 2-5s jitter, 12s timeout, fake UA.
No submissions — collection + scoring only. Warren clicks apply.

Run:  python3 job_scorer.py            # full daily run
      python3 job_scorer.py --dry       # print only, don't write
"""
import argparse, json, os, re, ssl, sys, time, urllib.request, random
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(BASE, "CORP-CRAWL")
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
CTX = ssl.create_default_context(); CTX.check_hostname = False; CTX.verify_mode = ssl.CERT_NONE

# ---- WARREN'S PROFILE (scoring weights) ----
# TWO TRACKS:
#  TRACK A (tech firms / key accounts): he wants MARKETING / PARTNERSHIPS / COMMUNITY /
#    PRODUCT-MARKETING. Property-mgmt AT a tech firm = ODD-FIT (low priority, not excluded).
#  TRACK B (real property-mgmt jobs): sourced via cl_crawler (Craigslist + RE boards), NOT here.
#  AE / quota sales = EXCLUDE (hit-but-high-failure; below even ODD).
# All BOARDS below are tech firms, so property/real-estate hits here are "at tech" = ODD.

# HOT (3): marketing / partnerships / community / product-marketing at tech firms
HOT = ["marketing","product marketing","product marketer","partner marketing","partnerships",
       "community manager","community","brand","demand generation","field marketing","event marketing",
       "content marketing","social media","advocacy","developer relations","devrel","evangelist",
       "growth marketing","communications","public relations","pr ","campaigns"]
# WARM (2): ops / program / finance / CRM (his core non-bullseye lane)
WARM = ["operations manager","program manager","project manager","bookkeeper","controller","accounting",
        "crm","netsuite","zoho","salesforce","recruiter","chief of staff","executive assistant",
        "business operations","strategy","analyst"]
# ODD (1): property / real-estate / facilities / leasing AT A TECH FIRM — odd fit, low priority
ODD = ["property manager","resident manager","assistant property","property management","occupancy",
       "hud","tax credit","lihtc","yardi","leasing","community manager","apartment","housing",
       "real estate","on-site","onsite","section 8","section 236","affordable","cos","certified occupancy",
       "general property","regional property","site manager","portfolio","building manager","facilities manager",
       "delinquen","turnover","lease up","recert","re-cert","variance","general ledger",
       "resident services","asset manager","facilities"]
# EXCLUDE (0): AE / quota sales (high failure) + pure engineering + LEGAL/COUNSEL (not his training)
C_TIER = ["account executive","enterprise","sales representative","sales rep","sales manager",
          "business development","sdr","quota","account manager"]
LEGAL_EXCLUDE = ["counsel","attorney","lawyer","paralegal","legal ","compliance","general counsel",
                 "law firm","litigation","regulatory"]
COLD_ENG = ["software engineer","machine learning","ml engineer","data scientist","research scientist",
             "infrastructure engineer","sre","devops","backend","frontend","full stack","algorithm",
             "compiler","kernel","phd"]

# DOG_CARE — SEPARATE STANDALONE TRACK (isolated; NOT mixed with tech/property scoring).
# Warren wants dog grooming (BEGINNER-FRIENDLY) + dog care as a distinct lane.
# NOTE: no greenhouse/ashby board posts grooming roles (Rover/Dogtopia run custom ATS),
#   so this tier is structurally ready + scans any pet board we add; live feed is MANUAL (DOG_TARGETS).
DOG_CARE = ["dog groomer","groomer","pet groomer","dog grooming","grooming","bather","dog bather",
            "kennel","kennel attendant","kennel technician","dog care","pet care","dog walker",
            "pet sitter","dog daycare","canine","animal care","pet care attendant",
            "beginner","entry level","no experience","trainee","apprentice"]

# Manual dog-care targets (own ATS, outside this script's greenhouse/ashby reach):
#   Rover -> https://www.rover.com/careers/  (Greenhouse-less, custom)
#   Dogtopia -> https://dogtopia.com/careers/  (custom)
# EXCLUDED: Petco / PetSmart — animal-cruelty concerns (Warren hard-line, 2026-07-24).
# Prefer independent/local groomers + Rover/Dogtopia only.
DOG_TARGETS = []

# ---- LIVE BOARDS (API-first; these answer datacenter IPs; verified 2026-07-20) ----
# NOTE: KEY accounts Intel / Nutanix / Linux Foundation / Stanford Health Care are NOT
#   on Greenhouse/Ashby — they run Workday / Teamtailor / Phenom People respectively, so
#   the scorer can't hit them. Tracked as MANUAL warm-lead targets (like APMEX) in
#   WARM-LEADS.md, NOT in BOARDS. Confirmed 2026-07-24 (all slug probes 404).
BOARDS = [
    # AI labs / neoclouds (your Replit + neocloud inbound lane)
    ("Fireworks AI", "greenhouse", "fireworksai"),
    ("Anyscale",     "ashby",      "anyscale"),
    ("OpenAI",       "ashby",      "openai"),
    ("Databricks",   "greenhouse", "databricks"),
    ("Carta",        "greenhouse", "carta"),
    ("Eve (a16z)",   "greenhouse", "eve"),
    ("Cedar",        "ashby",      "cedar"),
    ("Perplexity",   "ashby",      "perplexity"),
    ("Cerebras",     "ashby",      "cerebras"),
    ("Lambda Labs",  "ashby",      "lambda"),
    ("Scale AI",     "greenhouse", "scaleai"),
    ("Replit",       "ashby",      "replit"),
    ("Nebius",       "greenhouse", "nebius"),
    ("Crusoe",       "ashby",      "crusoe"),
    ("Anthropic",    "greenhouse", "anthropic"),
    ("Airbnb",       "greenhouse", "airbnb"),
    ("Watershed",    "ashby",      "watershed"),
    ("Ramp",         "ashby",      "ramp"),
    # more AI labs / neoclouds / dev-tooling (your Replit + neocloud inbound lane)
    ("Stability AI", "greenhouse", "stabilityai"),
    ("Character.AI", "ashby",      "character"),
    ("Modal",        "ashby",      "modal"),
    ("Cohere",       "ashby",      "cohere"),
    ("Runway",       "ashby",      "runway"),
    ("Pinecone",     "ashby",      "pinecone"),
    ("Weaviate",     "ashby",      "weaviate"),
    ("LangChain",    "ashby",      "langchain"),
    ("Cursor",       "ashby",      "cursor"),
    # agentic / AI tooling / local-first
    ("Nous Research","ashby",      "nous-research"),
    ("LlamaIndex",   "ashby",      "llamaindex"),
    ("AnythingLLM",  "ashby",      "anything"),
    # ---- ADDED 2026-07-27: LLM-ADJACENT VERTICALS (new industries, tokens-is-future thesis) ----
    # Voice / ASR
    ("Cartesia",     "ashby",      "cartesia"),
    ("Sierra",       "ashby",      "sierra"),
    ("AssemblyAI",   "greenhouse", "assemblyai"),
    ("Otter",        "greenhouse", "otter"),
    # Coding agents
    ("Cognition",    "ashby",      "cognition"),   # Devin
    ("Warp",         "ashby",      "warp"),
    ("Zed",          "ashby",      "zed"),
    # Legal AI
    ("Harvey",       "ashby",      "harvey"),
    # Support AI
    ("Intercom",     "greenhouse", "intercom"),
    # Eval / observability for LLMs
    ("LangSmith",    "ashby",      "langchain"),   # LangSmith shares LangChain's ashby board
    ("Braintrust",   "ashby",      "braintrust"),
    # Research / vertical answer-engines
    ("Genspark",     "ashby",      "genspark"),
    ("Elicit",       "ashby",      "elicit"),
    ("OpenEvidence", "ashby",      "openevidence"),  # healthcare AI
    # Video-gen
    ("Synthesia",    "ashby",      "synthesia"),
    # Vector / search infra
    ("Algolia",      "greenhouse", "algolia"),
    # Fintech infra (more)
    ("Mercury",      "greenhouse", "mercury"),
    ("Brex",         "greenhouse", "brex"),
    # Data cloud / warehouse
    ("ClickHouse",   "greenhouse", "clickhouse"),
    ("MotherDuck",   "ashby",      "motherduck"),
    ("Snowflake",    "ashby",      "snowflake"),
    ("MongoDB",      "greenhouse", "mongodb"),
    # Education AI
    ("Coursera",     "greenhouse", "coursera"),
    ("Duolingo",     "greenhouse", "duolingo"),
    # HR / recruiting AI (more)
    ("Greenhouse",   "greenhouse", "greenhouse"),
    # Robotics / AV (LLM-adjacent)
    ("Waymo",        "greenhouse", "waymo"),
    # ---- ADDED 2026-07-27: PROMOTED TO KEY (per Warren: these are all KEY, not normal) ----
    # Net / infra (VPS, CDN/edge)
    ("Vultr",        "ashby",      "vultr"),
    ("Cloudflare",   "greenhouse", "cloudflare"),
    ("Fastly",       "greenhouse", "fastly"),
    ("Netlify",      "greenhouse", "netlify"),
    ("Render",       "ashby",      "render"),
    ("Railway",      "ashby",      "railway"),
    # Observability (general)
    ("Datadog",      "greenhouse", "datadog"),
    ("New Relic",    "greenhouse", "newrelic"),
    # Security AI
    ("Zscaler",      "greenhouse", "zscaler"),
    # Markets / trading
    ("Robinhood",    "greenhouse", "robinhood"),
    ("Coinbase",     "greenhouse", "coinbase"),
    # Linux / dev ecosystem
    ("Canonical",    "greenhouse", "canonical"),
    ("GitLab",       "greenhouse", "gitlab"),
    # Storage peers
    ("Rubrik",       "greenhouse", "rubrik"),
    ("VAST Data",    "ashby",      "vast"),
    # Human-in-loop
    ("Surge AI",     "ashby",      "surge-ai"),
    ("Labelbox",     "greenhouse", "labelbox"),
    # metals / commodities
    # "tokens is the future" — pull every reachable model+inference co.
    ("Baseten",      "ashby",      "baseten"),
    ("Writer",       "ashby",      "writer"),
    ("ElevenLabs",   "ashby",      "elevenlabs"),
    ("Etched",       "ashby",      "etched"),
    ("Pika",         "ashby",      "pika"),
    ("Suno",         "ashby",      "suno"),
    ("Krea",         "ashby",      "krea"),
    ("Tenstorrent",  "greenhouse", "tenstorrent"),
    ("Inworld AI",   "ashby",      "inworld-ai"),
    # ---- ADDED 2026-07-27: EUROPEAN / ASIAN LLM cos (live greenhouse/ashby) ----
    ("Poolside",       "ashby",      "poolside"),
    ("Thinking Machines","ashby",   "thinking-machines"),
    ("Dust",           "ashby",      "dust"),
    ("Moonshot AI",    "ashby",      "moonshot"),   # Kimi — Chinese LLM, live on ashby (not Feishu)
    # payments / fintech (KEY — loaded with HOT mktg/partnerships/PM roles)
    ("Stripe",        "greenhouse", "stripe"),
    # ---- ADDED 2026-07-27: SaaS CONNECTIVITY / INFRA / PAYMENTS (healthy long-term thesis) ----
    # Warren's thesis: glue between SaaS (Zapier/n8n) + payments (Stripe) + dev infra is durable.
    ("Zapier",        "ashby",      "zapier"),
    ("Notion",        "ashby",      "notion"),
    ("Plaid",         "ashby",      "plaid"),
    ("Adyen",         "greenhouse", "adyen"),
    ("Supabase",      "ashby",      "supabase"),
    ("Linear",        "ashby",      "linear"),
    ("n8n",           "ashby",      "n8n"),
    # also live (verified 2026-07-27): Airtable(greenhouse:airtable), Twilio(greenhouse:twilio),
    #   Postman(greenhouse:postman), Vercel(greenhouse:vercel), Asana(greenhouse:asana),
    #   Workato(greenhouse:workato), Make(greenhouse:make), Calendly(greenhouse:calendly),
    #   Webflow(greenhouse:webflow), Figma(greenhouse:figma)
    ("Airtable",      "greenhouse", "airtable"),
    ("Twilio",        "greenhouse", "twilio"),
    ("Postman",       "greenhouse", "postman"),
    ("Vercel",        "greenhouse", "vercel"),
    ("Asana",         "greenhouse", "asana"),
    ("Workato",       "greenhouse", "workato"),
    ("Make",          "greenhouse", "make"),
    ("Calendly",      "greenhouse", "calendly"),
    ("Webflow",       "greenhouse", "webflow"),
    ("Figma",         "greenhouse", "figma"),
    # metals / commodities
    # KEY due to personal warm contact: high-school friend is a technical recruiter there
    # (name approx "Michelle Benoit" — confirm spelling). Cold board is fallback only.
    ("Juicebox",       "ashby",      "juicebox"),
    # metals / commodities
    # ---- ADDED 2026-07-27: SEMICONDUCTOR / DRAM / SOXL (KEY, via Workday adapter) ----
    # Warren: DRAM = KEY; SOXL underlyings = KEY. All run Workday (kind="workday", slug=careers URL).
    # NVIDIA, AMD, Broadcom, TSMC, ASML, Qualcomm, Applied Materials, Lam Research, Intel,
    #   TI, Marvell, Analog Devices, Arm, NXP, Micron, Samsung Semi, SK Hynix (DRAM/NAND).
    ("NVIDIA",        "workday", "https://nvidia.wd5.myworkdayjobs.com/en-US/NVIDIAExternalCareerSite"),
    ("AMD",           "workday", "https://careers.amd.com/"),
    ("Broadcom",      "workday", "https://careers.broadcom.com/"),
    ("TSMC",          "workday", "https://www.tsmc.com/english/careers"),
    ("ASML",          "workday", "https://www.asml.com/en/careers"),
    ("Qualcomm",      "workday", "https://careers.qualcomm.com/"),
    ("Applied Materials","workday","https://careers.appliedmaterials.com/"),
    ("Lam Research",  "workday", "https://careers.lamresearch.com/"),
    ("Intel",         "workday", "https://intel.wd1.myworkdayjobs.com/External"),
    ("Texas Instruments","workday","https://careers.ti.com/"),
    ("Marvell",       "workday", "https://www.marvell.com/company/careers.html"),
    ("Analog Devices", "workday", "https://careers.analog.com/"),
    ("Arm",           "workday", "https://www.arm.com/careers"),
    ("NXP",           "workday", "https://www.nxp.com/company/careers"),
    ("Micron",        "workday", "https://micron.wd1.myworkdayjobs.com/en-US/External"),
    ("Samsung Semiconductor","workday","https://www.samsung.com/us/semiconductor/careers/"),
    ("SK Hynix",      "workday", "https://careers.sk.com/"),
    # NOTE — these MAJOR LLM cos are NOT on greenhouse/ashby (Workday/own ATS), so the
    #   scorer can't crawl them. Track MANUALLY in WARM-LEADS.md like Intel/Nutanix:
    #   Groq, Mistral AI, Together AI, xAI, Hugging Face, Replicate, AI21 Labs, SambaNova,
    #   Predibase, Deepgram, HeyGen, MosaicML, Inflection. (slug probes all 404'd 2026-07-27)
    #   EUROPEAN manual-only (404'd 2026-07-27): Aleph Alpha, Silo AI, LightOn, Sakana AI,
    #   Preferred Networks, Upstage, H/France. ASIAN manual (Feishu/own ATS): DeepSeek, Zhipu,
    #   MiniMax, 01.AI, StepFun, Baichuan, Qwen/Alibaba, Tencent, ByteDance.
    # APMEX: no public greenhouse/ashby board (404) — W0 personal warm lead via CFO handshake,
    #   tracked manually in WARM-LEADS.md. SchiffGold/Euro Pacific (Peter Schiff) likewise manual.
    # Chinese LLM cos (Kimi/Moonshot, etc.) live on Feishu/LLM-specific boards, not
    #   greenhouse/ashby — tracked manually in WARM-LEADS.md, not scraped by this script.
]

# ---- RELATED ACCOUNTS (2nd-ring, auto-spun from KEY — LOWER PRIORITY) ----
# Warren: "spin up another tier of related companies... slightly lower priority... I only
# care about HOT matches from this segment; WARM is okay." These are peers/ecosystem firms
# of the KEY accounts. Tech peers have live Greenhouse/Ashby boards -> real leads.
# (Metals/firearms/Stanford-med related live in cl_crawler RELATED_ACCOUNTS as click-links.)
RELATED_BOARDS = [
    # All former RELATED cos promoted to KEY per Warren (2026-07-27): net/infra, observability,
    # security, markets, linux, storage, human-in-loop. RELATED now empty by design.
]

# DOG_BOARDS — ISOLATED dog-care track (NOT tech/property). Currently EMPTY: no
#   greenhouse/ashby board posts grooming roles. Add a pet board here only if it gains a
#   live greenhouse/ashby API. Manual sweep targets (own ATS, cruelty-free only):
#   Rover, Dogtopia, local independent groomers — see DOG_TARGETS above.
DOG_BOARDS = [
]

def fetch(url, t=12):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        return urllib.request.urlopen(req, timeout=t, context=CTX).read().decode("utf-8","replace")
    except Exception as e:
        return f"__ERR__{e}"

_WB = re.compile(r"[a-z0-9]")
def _has(text, kw):
    # word-boundary-ish match so "healthcare" != "housing", "marketing" != "field marketing" dup
    i = text.find(kw)
    if i < 0: return False
    before = text[i-1] if i > 0 else " "
    after = text[i+len(kw)] if i+len(kw) < len(text) else " "
    return not (_WB.match(before) or _WB.match(after))

def score(title):
    tl = title.lower()
    if any(_has(tl, k) for k in COLD_ENG) and not (
        any(_has(tl, k) for k in HOT) or any(_has(tl, k) for k in WARM) or any(_has(tl, k) for k in ODD)):
        return 0, [], []   # pure-eng, skip
    if any(_has(tl, k) for k in C_TIER):
        return 0, [], []   # AE/quota sales — EXCLUDE (below even ODD)
    if any(_has(tl, k) for k in LEGAL_EXCLUDE):
        return 0, [], []   # counsel/legal/compliance — not his training, EXCLUDE
    h = [k for k in HOT if _has(tl, k)]
    w = [k for k in WARM if _has(tl, k)]
    o = [k for k in ODD if _has(tl, k)]
    if h: return 3, h, w + o
    if w: return 2, w, o
    if o: return 1, o, w
    return 0, h, w

def score_dog(title):
    """Isolated DOG-CARE track. Returns (matched_keywords_list) or [] if no dog-care hit.
    NEVER mixes with tech/property scoring."""
    tl = title.lower()
    hits = [k for k in DOG_CARE if _has(tl, k)]
    return hits

def parse_greenhouse(slug):
    out = []
    raw = fetch(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true")
    if raw.startswith("__ERR__"): return raw, []
    try:
        for j in json.loads(raw).get("jobs", []):
            locs = j.get("location", [])
            loc = ", ".join(x.get("location",{}).get("name","") for x in locs if isinstance(x,dict)) if isinstance(locs,list) else ""
            out.append((j.get("title",""), (j.get("departments") or [{}])[0].get("name","") if j.get("departments") else "", loc, j.get("absolute_url","")))
    except Exception: pass
    return None, out

def parse_ashby(slug):
    out = []
    raw = fetch(f"https://api.ashbyhq.com/posting-api/job-board/{slug}")
    if raw.startswith("__ERR__"): return raw, []
    try:
        for j in json.loads(raw).get("jobs", []):
            out.append((j.get("title",""), j.get("department",{}).get("name","") if isinstance(j.get("department"),dict) else "", ", ".join(j.get("locationNames",[]) or []), j.get("jobUrl","")))
    except Exception: pass
    return None, out

# ---- WORKDAY ADAPTER (2026-07-27, Warren) ----
# Many KEY cos (DRAM/SOXL semis, Intel, etc.) run Workday, not Greenhouse/Ashby.
# Workday exposes a JSON API at /wday/cxs/{tenant}/{board}/jobs via POST.
# A Workday careers URL looks like:
#   https://<tenant>.wd<digits>.myworkdayjobs.com/<lang>/<BoardName>
# We extract tenant + board and POST {limit, offset} to paginate.
import urllib.parse as _up
def _workday_endpoints(url):
    """Return (api_url, base_url) for a Workday careers URL."""
    p = _up.urlparse(url)
    host = p.netloc
    tenant = host.split(".")[0]
    seg = [s for s in p.path.split("/") if s]
    board = seg[-1] if seg else ""
    api = f"https://{host}/wday/cxs/{tenant}/{board}/jobs"
    return api, f"https://{host}/{board}"

def parse_workday(url):
    out = []
    api, base = _workday_endpoints(url)
    offset = 0; limit = 10; tries = 0   # Workday caps page size (limit>~20 -> HTTP 400)
    while tries < 200:
        try:
            data = json.dumps({"limit": limit, "offset": offset}).encode()
            req = urllib.request.Request(api, data=data,
                 headers={"User-Agent": UA, "Content-Type": "application/json", "Accept": "application/json"})
            raw = urllib.request.urlopen(req, timeout=15, context=CTX).read().decode("utf-8","replace")
            d = json.loads(raw)
        except Exception as e:
            return f"__ERR__{e}", []
        jobs = d.get("jobPostings", [])
        if not jobs:
            break
        for j in jobs:
            title = j.get("title") or j.get("businessTitle") or ""
            locs = j.get("locations") or j.get("location") or []
            if isinstance(locs, list):
                loc = ", ".join(x.get("name","") if isinstance(x,dict) else str(x) for x in locs[:3])
            else:
                loc = str(locs)
            dept = j.get("jobFamily") or j.get("department") or ""
            path = j.get("externalPath") or j.get("absoluteUrl") or ""
            url2 = path if path.startswith("http") else (base + path if path else "")
            out.append((title, dept, loc, url2))
        total = d.get("total", 0)
        offset += limit; tries += 1
        if offset >= total:
            break
    return None, out

# ---- GENERIC HTML FALLBACK (custom ATS that isn't WD/GH/Ashby) ----
_A_RE = re.compile(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>([^<]{4,120})</a>', re.I)
def parse_html(url):
    out = []
    raw = fetch(url, t=15)
    if raw.startswith("__ERR__"): return raw, []
    seen = set()
    for href, text in _A_RE.findall(raw):
        t = text.strip(); tl = t.lower()
        if any(k in tl for k in ("marketing","manager","operations","partnership","community",
             "finance","recruit","sales","product","director","lead","specialist","analyst",
             "engineer","designer","strategy","success","account")):
            if t not in seen and len(t) > 8:
                seen.add(t)
                u = href if href.startswith("http") else (_up.urljoin(url, href))
                out.append((t, "", "", u))
    return None, out

def dispatch(name, kind, slug):
    """Route to the right parser. kind: greenhouse | ashby | workday | html."""
    if kind == "greenhouse": return parse_greenhouse(slug)
    if kind == "ashby":      return parse_ashby(slug)
    if kind == "workday":    return parse_workday(slug)   # slug = full careers URL
    if kind == "html":       return parse_html(slug)      # slug = full careers URL
    return f"__ERR__unknown kind {kind}", []

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dry", action="store_true"); args = ap.parse_args()
    os.makedirs(OUTDIR, exist_ok=True)
    rows = []
    for name, kind, slug in BOARDS:
        err, jobs = dispatch(name, kind, slug)
        if err:
            print(f"[skip] {name}: {err[:60]}", flush=True); time.sleep(1); continue
        for title, dept, loc, url in jobs:
            s, h, w = score(title)
            if s: rows.append((name, title, dept, loc, url, s, h+w, "KEY"))
        print(f"[ok] {name}: {len(jobs)} roles, {sum(1 for j in jobs if score(j[0])[0])} matched", flush=True)
        time.sleep(random.uniform(2.0, 5.0))
    for name, kind, slug in RELATED_BOARDS:
        err, jobs = dispatch(name, kind, slug)
        if err:
            print(f"[skip] 🔻{name}: {err[:60]}", flush=True); time.sleep(1); continue
        for title, dept, loc, url in jobs:
            s, h, w = score(title)
            if s: rows.append((name, title, dept, loc, url, s, h+w, "REL"))
        print(f"[ok] 🔻{name}: {len(jobs)} roles, {sum(1 for j in jobs if score(j[0])[0])} matched", flush=True)
        time.sleep(random.uniform(2.0, 5.0))
    # 🐕 DOG-CARE — isolated scan (never mixed into tech/property tiers)
    dog_rows = []
    for name, kind, slug in DOG_BOARDS:
        err, jobs = dispatch(name, kind, slug)
        if err:
            print(f"[skip] 🐕{name}: {err[:60]}", flush=True); time.sleep(1); continue
        for title, dept, loc, url in jobs:
            dh = score_dog(title)
            if dh: dog_rows.append((name, title, dept, loc, url, dh))
        print(f"[ok] 🐕{name}: {len(jobs)} roles, {len(dog_rows)} dog-care matched", flush=True)
        time.sleep(random.uniform(2.0, 5.0))

    rows.sort(key=lambda r: -r[5])
    date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    hot = sum(1 for r in rows if r[5]==3)
    warm = sum(1 for r in rows if r[5]==2)
    odd = sum(1 for r in rows if r[5]==1)
    key_n = sum(1 for r in rows if r[7]=="KEY")
    rel_n = sum(1 for r in rows if r[7]=="REL")
    kh = sum(1 for r in rows if r[7]=="KEY" and r[5]==3); rk_h = sum(1 for r in rows if r[7]=="REL" and r[5]==3)
    kw = sum(1 for r in rows if r[7]=="KEY" and r[5]==2); rk_w = sum(1 for r in rows if r[7]=="REL" and r[5]==2)
    lines = [f"# Daily Job Digest — {date} (UTC)", "",
             f"**{len(rows)} matches — 🔥{hot} HOT · ✅{warm} WARM · 🟠{odd} ODD-FIT (property/real-estate at tech; low priority) · AE/sales excluded** across {len(BOARDS)+len(RELATED_BOARDS)} live boards.", "",
             f"**TIER SPLIT — KEY accounts: {key_n} matches (🔥{kh} HOT / ✅{kw} WARM) · 🔻 RELATED (2nd-ring, lower priority): {rel_n} matches (🔥{rk_h} HOT / ✅{rk_w} WARM)**", ""]
    for tier, label in [(3, "## 🔥 HOT — marketing / partnerships / community / product-mktg (tech firms)"),
                        (2, "## ✅ WARM — ops / program / finance / CRM (core lane)"),
                        (1, "## 🟠 ODD-FIT — property / real-estate / facilities AT A TECH FIRM (low priority, odd fit)")]:
        tier_rows = [r for r in rows if r[5] == tier]
        if not tier_rows:
            continue
        lines.append(label)
        lines.append("")
        for r in tier_rows:
            tag = "🔻 " if r[7]=="REL" else ""
            lines.append(f"**[{tag}{r[0]}]** {r[1]}")
            lines.append(f"- dept: {r[2]} · loc: {r[3]}")
            lines.append(f"- matched: {', '.join(r[6])}")
            if r[4]: lines.append(f"- {r[4]}")
            lines.append("")
    # 🐕 DOG-CARE — separate isolated section (NOT counted in HOT/WARM/ODD totals)
    if dog_rows:
        lines.append("")
        lines.append("## 🐕 DOG-CARE — dog grooming (beginner-friendly) / dog care (standalone track)")
        lines.append("")
        for r in dog_rows:
            lines.append(f"**[{r[0]}]** {r[1]}")
            lines.append(f"- dept: {r[2]} · loc: {r[3]}")
            lines.append(f"- matched: {', '.join(r[5])}")
            if r[4]: lines.append(f"- {r[4]}")
            lines.append("")
        lines.append("**Manual sweep (own ATS, not auto-crawled):** Rover (rover.com/careers) · Dogtopia (dogtopia.com/careers) · local independent groomers. EXCLUDED: Petco/PetSmart (animal-cruelty concerns).")
        lines.append("")
    text = "\n".join(lines)
    if not args.dry:
        with open(os.path.join(OUTDIR, f"daily-{date}.md"), "w") as f: f.write(text)
        print(f"[done] wrote CORP-CRAWL/daily-{date}.md ({len(rows)} matches)", flush=True)
    else:
        print(text)

if __name__ == "__main__":
    main()
