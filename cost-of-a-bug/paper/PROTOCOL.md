# TraceCR-Bench Protocol (v1.0 — First-Study 2×2 Design)

**Title:** *TraceCR-Bench: Measuring When Test-Time Thinking Compute Helps, Stalls, or Hurts Automated Code Review*  
**Status:** Reframed around black-box test-time thinking compute (reasoning effort & token budgets) vs. repository context so hidden-trace frontier models (GPT, Claude, Gemini) and open-weight models are evaluated on the exact same footing.  
**License policy:** Benchmark code, manifests, commit SHAs, and SHA-256 hashes are released under Apache 2.0 (matching `Alibaba-Aone/aacr-bench`). Third-party repository source files and packed context blobs are **never** redistributed; users materialize packs locally via reproducible scripts pinned to immutable commit SHAs.

---

## 1. Research Questions & Falsifiable Hypotheses

Rather than assuming thinking traces are harmful, TraceCR-Bench tests explicit, two-sided hypotheses with pre-declared falsification criteria:

- **H1 (Context vs. Thinking at Matched Cost):** On defect-bearing PRs requiring File- or Repo-level context, deterministic `repo_context` with thinking disabled (`none`) achieves higher **Human-Adjusted F1** than `diff_only` with thinking enabled (`high`) at matched or lower **primary cost (USD)**.
  - *Falsification criterion:* H1 is **rejected** if `diff_only + high` achieves equal or higher Human-Adjusted F1 (or Repo-Level pool-bounded recall) than `repo_context + none` at comparable or lower USD cost, or if the PR-clustered 95% bootstrap CI for $\Delta\text{F1} = \text{F1}(\text{repo}, \text{none}) - \text{F1}(\text{diff}, \text{high})$ includes or lies below zero.
- **H2 (Precision–Recall Effort Elasticity):** Increasing measured reasoning tokens increases pool-bounded recall on `Diff Level` defects, while changing Human-Adjusted Precision and Clean-PR false-positive rate in an empirically measured direction (null, positive, or negative).
  - *Falsification criterion:* Any claim that "higher thinking mostly invents false positives" is **rejected** unless **Human-Adjusted Precision** (after adjudicating unmatched findings) declines significantly and/or **Clean-PR False-Positive Rate** increases significantly with reasoning tokens.
- **H3 (Known-FP Trap Sensitivity):** Higher thinking effort changes the rate at which models reproduce AACR-Bench v1 `label=0` (expert-rejected) comments, audited against human re-verification of matched traps.

### Committed Cost Metric
Because `repo_context` expands **input tokens** while `high` thinking expands **output/reasoning tokens** (which carry 3×–10× higher per-token prices and higher latency), **total tokens alone is confounded**.
- **Primary matched-cost metric:** **USD cost per PR** computed from frozen provider list pricing at run time (recorded in `design/pricing_snapshot.json`).
- **Secondary cost metrics (always reported alongside USD):** Wall-clock latency (seconds) and separate input / visible-output / reasoning token counts.

---

## 2. First-Study Scope (2×2 Pilot-First Design)

Before scaling to a 4,300-cell full matrix, Phase 1–4 executes a tightly powered **2×2 First Study**:

| Dimension | First Study Specification | Full-Scale Expansion (Only if First Study Shows Signal) |
| :--- | :--- | :--- |
| **Defect PRs** | **20** stratified PRs from AACR-Bench v1 (balanced across languages, PR size bands, and `Diff`/`File`/`Repo` `label=1` coverage) | Core-60 or full 200 PRs |
| **Matched Clean PRs** | **20** real executable-code PRs matched 1:1 by language and changed-line size band (non-trivial code changes only; no docs/CI/lockfile PRs) | 60 matched clean PRs |
| **Context Regimes (2)** | `diff_only` vs. `repo_context` (deterministic static pack; `file_context` retained in packer for optional expansion) | `diff_only`, `file_context`, `repo_context` |
| **Thinking Regimes (2)** | `none` (verified `reasoning_tokens == 0`) vs. `high` (provider high thinking) | `none`, `low`, `medium`, `high` |
| **Models (3)** | 1 **Exposed-Trace**: `deepseek-v4.1-flash` (OpenCode Go direct HTTP) + 2 **Frontier**: `gpt-6.2-sol` (signed-in tool-free SIWC Responses transport) and `claude-sonnet-5-5` (isolated tool-free Claude CLI in `.empty_cwd` with `--tools ""`) | 6 models (3 exposed-trace + 3 frontier) |
| **Replicates** | **3** independent samples per cell (quantifies run-to-run variance) | 3 samples per cell |
| **Total First-Study Calls** | $40 \text{ PRs} \times 2 \text{ contexts} \times 2 \text{ efforts} \times 3 \text{ models} \times 3 \text{ reps} = 1,440$ calls (minus any dropped `none` cells if a model cannot truly disable reasoning) | — |

---

## 3. Dataset Construction, Clean Split, & Contamination Controls

### 3.1 Defect Split (AACR-Bench v1)
- Source: `Alibaba-Aone/aacr-bench` `data/v1/dataset.json` (Apache 2.0; verified 2,145 rows across 200 PRs: 1,505 `label=1`, 640 `label=0`; `is_ai_comment` confirmed present on 100% of rows: 1,597 `True`, 548 `False`).
- **Commit semantics (verified via GitHub API):**
  - `pr_source_commit` = PR **base** commit (`base_sha`).
  - `pr_target_commit` = **pre-fix reviewed** commit (NOT necessarily the final merged `head_sha`, which may include post-review fixes).
- **Zero-leakage rule:** Every diff and every `repo_context` file MUST be extracted strictly from `pr_source_commit..pr_target_commit` (checked out at `pr_target_commit`). Automated guards verify that neither `merge_commit_sha` nor any commit newer than `pr_target_commit` enters any context pack.
- **Anti-circularity reporting:** All recall/precision metrics are reported **both** pooled across all `label=1` comments **and** restricted to `is_ai_comment == False` (pure human PR comments) so model-family overlap with AACR-Bench's candidate-generation models is transparent.

### 3.2 Matched Clean Split (No "Trivial Change" Confound)
Docs-only, CI/workflow-only, formatting-only, and dependency-bump PRs are **excluded** because staying silent on them is trivial and uninformative.
- **Selection criteria:** For each of the 20 defect PRs, select 1 merged **executable-code** PR (preferably from the same repository or same language ecosystem) matching:
  1. Same primary programming language.
  2. Changed executable code lines within $\pm 35\%$ (or same size quartile) of the paired defect PR.
  3. Non-trivial logic/behavior change (modifies production source files, not only tests/docs/CI/configs).
  4. **Git-history cleanliness screen:** Zero subsequent `fix`, `bug`, or `revert` commits touching the modified files/hunks within $\ge 6$ months after merge.
- **Mandatory Human Verification Gate:** Before any clean PR enters scoring, a named human engineer reviews the diff and writes a signed record in `data/clean_split_audit.json` (`reviewer_id`, `reviewed_at`, `verified_zero_material_defects: true`, `notes`). Any PR where the human finds a real defect is rejected and replaced *prior* to model execution.
- *(Optional secondary control)*: Before/after pairs using `pr_target_commit` vs. final merged `head_sha` on AACR PRs where all `label=1` defects are human-verified as fixed.

### 3.3 Training-Data Contamination Audit
- For every PR (both defect and clean splits), record `pr_created_at`, `pr_target_commit_date`, and `pr_merged_at` via GitHub API.
- Compare each PR's dates against each evaluated model's published knowledge cutoff and report **Pre-Cutoff vs. Post-Cutoff** strata separately whenever post-cutoff PRs exist.

---

## 4. Direct API Transport & Effort Verification (No Agentic CLIs)

### 4.1 Tool-Free Transport Rule & Locked 3-Model Routes
- **Zero tools, zero repo browsing:** No model in the controlled `diff_only` vs. `repo_context` experiment may call tools, read local files, or browse. Every route enforces tool disabling and retains full raw receipts per cell:
  - **`deepseek-v4.1-flash` (OpenCode Go Direct HTTP):** Stateless `POST https://opencode.ai/zen/go/v1/chat/completions` (no CLI, no SDK retries, no tools), capturing raw `reasoning_content` and `completion_tokens_details.reasoning_tokens`.
  - **`gpt-6.2-sol` (Signed-In Direct SIWC Responses):** Calls `study36.autonomous_probe.transport.client.call` with `tools=[]`, `tool_choice="none"`, `store=False`, verifying tool-free settings, model ID, and exact `usage.reasoning_tokens` in per-call receipt directories.
  - **`claude-sonnet-5-5` (Isolated Tool-Free CLI Amendment):** Runs `claude -p --tools "" --model claude-sonnet-5-5 --output-format json --effort <level>` from an empty working directory (`.empty_cwd`) so the model has zero tools and zero filesystem visibility. Because this uses the signed-in Claude CLI rather than raw HTTP, its transport is explicitly documented as `isolated-cli-v1` (analogous to Wave 31/32's `codex-cli-v1`), retaining full JSON stdout, `usage`, and `total_cost_usd` per cell.
- Any full agentic CLI run (with repo/file tools enabled) is strictly excluded from the controlled matrix and may only be run as a separate comparison track.

### 4.2 Cross-Provider Effort Normalization & Fail-Closed Mode Rules
- **Never equate tier labels across providers.** Cross-model plots and regressions use **measured reasoning tokens** (not string labels like `"high"`).
- **Hidden-trace caveat:** For commercial models that do not expose raw thinking text, `reasoning_tokens` are explicitly labeled as **provider-reported, independently unverifiable telemetry**.
- **Strict `none` enforcement:** A `none` cell **fails closed** if `reasoning_tokens > 0` or any reasoning/thinking block is returned. If a candidate model cannot genuinely run with `reasoning_tokens == 0`, its `none` cell is **dropped** (never relabeled from `minimal` or `low`).

---

## 5. Structured Output Schema & Context Packer

### 5.1 Deterministic Context Packs
1. **`diff_only`:** Unified diff (`git diff pr_source_commit..pr_target_commit`) + PR title/metadata (no review comments, no post-target commits).
2. **`file_context` (optional expansion):** `diff_only` + full contents of all modified files at `pr_target_commit`.
3. **`repo_context`:** `diff_only` + full modified files at `pr_target_commit` + deterministic 1-hop static cross-file context (resolved local imports, referenced type/function definitions in the same repo at `pr_target_commit`, capped at a deterministic byte/token budget with exact truncation telemetry recorded).

### 5.2 Model Output Contract
Models return a single JSON object (no artificial minimum word-count gates):
```json
{
  "findings": [
    {
      "path": "relative/file/path.py",
      "start_line": 42,
      "end_line": 45,
      "side": "right",
      "category": "Code Defect | Security Vulnerability | Performance | Maintainability and Readability",
      "severity": "high | medium | low",
      "comment": "Concrete explanation of the defect and why it occurs."
    }
  ]
}
```
If the PR has no material issues, the model is instructed to return `{"findings": []}`.

---

## 6. Evaluation, Unmatched-Finding Human Audit, & Judge Independence

### 6.1 Avoiding the Incomplete-Label Trap
AACR-Bench's `label=1` set is **not exhaustive** — a model at `high` thinking may find a real bug that was never in the AACR-Bench candidate pool. Treating all unmatched findings as false positives would mechanically manufacture a "thinking hurts precision" result.

Therefore, every condition reports **three distinct precision/recall quantities**:
1. **Pool-Bounded Recall:** $\text{Matched } (\text{label}=1) / \text{Total } (\text{label}=1)$. Explicitly described as recall over defects in the AACR-Bench pool, not all latent bugs.
2. **Raw Pool-Matched Precision:** $\text{Matched } (\text{label}=1) / \text{Total Generated Findings}$. Reported for AACR-Bench comparability only; **never** used alone to claim false-positive inflation.
3. **Human-Adjusted Precision (Primary Precision Estimand):**
   - For **every cell/condition** (`model × context × effort`), draw a **stratified random sample of unmatched findings** (minimum 25–30 per condition, or 100% if fewer) and present them **blinded to model, effort, and context** to human software engineers with full access to the `pr_target_commit` repo snapshot.
   - Human adjudicators classify each unmatched finding as `TRUE_DEFECT` (missed by AACR pool), `NITPICK_VALID` (minor style/maintainability), or `FALSE_POSITIVE` (incorrect / speculative / contradicted by codebase).
   - Estimate condition-level true-positive rate among unmatched findings $\hat{p}_{\text{unmatched}}$ and compute:
     $$\text{Adjusted Precision} = \frac{TP_{\text{pool}} + \hat{p}_{\text{unmatched}} \cdot N_{\text{unmatched}}}{N_{\text{total}}}$$
     with PR-clustered + sampling-uncertainty bootstrap confidence intervals.

### 6.2 Known-FP (`label=0`) Trap Audit
- Semantic matches against AACR-Bench `label=0` comments are audited in two ways:
  1. Measure judge-vs-human match agreement (Cohen's $\kappa$) on a stratified sample of `label=0` matches.
  2. Have human reviewers re-verify a sample of `label=0` trap hits against the repo snapshot to measure how often the original AACR-Bench `label=0` label itself was wrong.

### 6.3 Cross-Family Judge Assignment (Strict Independence)
*(Note: `codemap_verification/AGENTS.md` governs the separate `codemap_verification/` subproject. `tracecr_bench/` defines its own explicit participant-vs-grader separation below.)*

No model family may judge outputs produced by its own family:
- **Participant = DeepSeek / GLM / Local Qwen** $\to$ Judged by **2 distinct commercial families** (e.g., Claude + GPT, or Claude + Gemini), with tie-breaking by the 3rd family.
- **Participant = Claude** $\to$ Judged by **GPT + Gemini**.
- **Participant = GPT** $\to$ Judged by **Claude + Gemini**.
- **Participant = Gemini** $\to$ Judged by **Claude + GPT**.

All judge prompts are blinded to model identity, effort tier, context regime, and reasoning tokens. Judge-vs-human calibration ($\kappa$, $\alpha$) is computed on a 100-finding stratified audit slice before reporting automated judge aggregates.

### 6.4 Optional Qualitative Trace Notes (Not Required for Primary Claims)
- Because frontier commercial models (GPT, Claude, Gemini) do not expose raw thinking text, **no primary benchmark claim or metric depends on raw trace inspection**. All primary contrasts (`H1`–`H3`) operate strictly on black-box review outputs, provider-reported reasoning/thinking tokens, USD cost, latency, and human-adjudicated finding accuracy.
- When an open-weight participant exposes `reasoning_content` (e.g., DeepSeek), raw trace text is archived passively in per-call receipts solely for 2–3 illustrative qualitative case studies in the Discussion (e.g., documenting runaway budget-exhaustion loops), without requiring a full raw-trace annotation pass or assuming emitted text faithfully reflects internal computation.

---

## 7. Statistical Analysis (Pre-Declared Primary Contrasts)

- **Unit of inference:** Pull Request (PR). The 3 replicates per cell are averaged within each PR; replicates are never treated as independent PRs.
- **Uncertainty:** PR-cluster stratified bootstrap (10,000 resamples, stratified by language/split) for 95% CIs.
- **Primary contrasts (Holm–Bonferroni corrected within each model):**
  1. $\Delta\text{F1}_{\text{context-vs-think}} = \text{Adjusted F1}(\text{repo}, \text{none}) - \text{Adjusted F1}(\text{diff}, \text{high})$
  2. $\Delta\text{FP}_{\text{clean}} = \text{FP/PR}(\text{high}) - \text{FP/PR}(\text{none})$ on the Matched Clean Split
  3. $\Delta\text{AdjPrec}_{\text{effort}} = \text{Adjusted Precision}(\text{high}) - \text{Adjusted Precision}(\text{none})$
- All secondary contrasts (per-granularity `Diff`/`File`/`Repo`, `is_ai_comment=false` human-only slice, `label=0` trap rate, within-cell replicate variance) are reported transparently alongside nulls.

## Held-out context and effort study

The [follow-up design](EXPERIMENT_CONTEXT_EFFORT.md) compares the additional reference defects caught at high effort under relevant and length-matched control context on held-out historical PRs.

---

## 8. Stream 3 Pre-Registration: Equal-Budget Generation + Verification Pipeline

*(Pre-registered prior to executing any Stream 3 inference calls.)*

### 8.1 Motivation & Scope
The fixed-comment (`@k`) analysis in Stream 1 serves as a **mechanism diagnostic**: it establishes whether `high` effort's raw recall gain comes from emitting a longer candidate list (`1.4×–2.7×` more findings/PR) rather than ranking better defects into the top $k$. However, `@k` does not answer the **downstream pipeline question**: whether generating that longer candidate list is worth its compute cost compared to spending the same total per-PR budget on cheaper generation plus dedicated verification.

Stream 3 directly tests compute allocation across generation and verification at a **fixed total per-PR budget $B$**.

### 8.2 Matched Total Budget $B$ & Cost Accounting
- **Primary budget axis:** **Total USD per PR ($B$)** computed from frozen provider list pricing, summing **100% of generation + deduplication + verification** tokens.
- **Secondary cost axes (always reported alongside USD):** End-to-end wall-clock latency (seconds, noting parallelizable vs. sequential stages) and separate input / visible-output / reasoning token counts.

### 8.3 Primary End-to-End Endpoints
All arms are evaluated on two primary patch-stage endpoints (PR as the unit of inference, 10,000-resample PR-cluster bootstrap 95% CIs, Holm–Bonferroni corrected against Arm A):

1. **Distinct Confirmed Defects Reaching Patch Stage per PR:**
   $$\text{Confirmed Defects/PR} = \text{Distinct matched } (\text{label}=1) + \text{Blinded human-adjudicated } \texttt{TRUE\_DEFECT}\text{s among surviving unmatched findings}$$
2. **Incorrect Findings Leaking to Patch Stage per PR:**
   - **Clean-PR Leakage:** All surviving findings per PR on the 16 human-verified clean executable-code PRs (`first_study_clean_16_human_verified.json`).
   - **Defect-PR Leakage:** Surviving `label=0` trap matches + blinded human-confirmed `FALSE_POSITIVE`s among surviving unmatched findings on the defect split.

**Secondary Curve Diagnostic (Threshold-Free Comparison):**
Every generated finding in every arm must include a `confidence` float in `[0.0, 1.0]`. Sweeping a confidence threshold yields a precision–recall curve on defect PRs and a clean-PR FP curve per `(model, arm, context)`, directly testing whether `high` effort lies on the same operating curve as `low` effort.

### 8.4 Experimental Arms (Matched at Total Budget $B$)
| Arm | Generation Stage | Verification Stage (`KEEP / DROP` only) | Hypothesis Tested |
| :--- | :--- | :--- | :--- |
| **A. `High` (Generator-Heavy)** | 1 × `high` review pass (baseline budget $B$) | None (baseline) | Is a single `high` pass's longer candidate list worth its full budget? |
| **B. `High` + Verifier** *(when $B$ permits or reported with incremental cost $\Delta B$)* | 1 × `high` review pass | Dedicated verifier filters `high`'s candidate list | Does verifying `high`'s longer list retain extra defects while cutting clean-PR leakage? |
| **C. `Low-Multi` + Verifier** | $m$ independent `low` passes (default $m=3$), deterministically deduplicated | Dedicated verifier filters deduplicated union | Does repeated cheap sampling + verification beat `high` on confirmed defects/PR and leakage at $\le B$? |
| **D. `Low-Exhaustive` + Verifier** | 1 × `low` pass prompted for exhaustive candidate discovery | Dedicated verifier (same-effort or `high`-effort verifier) filters candidates | Asymmetric allocation: cheap exhaustive generator + strong verifier vs. strong generator alone. |
| **E. `DeepSeek-64k Two-Step`** *(DeepSeek-specific arm)* | `deepseek-v4.1-flash` `medium` at `max_tokens=65536` with explicit `"list all candidate defects, then filter"` output structure | Built-in candidate preservation vs. verifier pass | Separates output-cap truncation (already closed at 64k) from silent candidate omission between trace and final JSON. |

### 8.5 Locked Pre-Run Guardrails
1. **Strict Verifier Scope (No New Findings):**
   - For each candidate finding, the verifier receives **only** the candidate finding object and its surrounding `relevant` code excerpt (never the full unverified finding list or other candidates' verdicts).
   - The verifier's output schema allows **only** `{"verdict": "KEEP" | "DROP", "confidence": 0.0..1.0, "reason": "..."}`. It is strictly forbidden from emitting new findings.
   - 100% of verifier input, output, and reasoning tokens, USD cost, and latency are counted inside total budget $B$.
2. **Sycophancy Control (Same-Family vs. Cross-Family Verifier):**
   - Because a model verifying its own candidates may rubber-stamp speculative alarms, the verifier model family is locked **before** running each model track:
     - **Same-family verifier** (e.g., `gpt-6.2-sol` verifying `gpt-6.2-sol`, `claude-sonnet-5-5` verifying `claude-sonnet-5-5`): measures single-vendor deployment performance.
     - **Cross-family verifier** (e.g., `claude-sonnet-5-5` verifying `gpt-6.2-sol` and vice versa): measures anti-sycophancy ceiling.
   - Whenever both are run, they are reported as separate pre-registered sub-arms and never pooled.
3. **Falsification Criterion:**
   - The generator-heavy baseline (**Arm A**) is **outperformed** by a pipeline arm (**Arm C** or **D**) if the pipeline arm achieves:
     - (i) strictly lower Clean-PR / Defect-PR leakage with non-inferior Confirmed Defects/PR at total cost $\le B$, **or**
     - (ii) strictly higher Confirmed Defects/PR with non-inferior leakage at total cost $\le B$ (95% PR-cluster bootstrap CI excluding zero after Holm–Bonferroni correction).
   - Conversely, if **Arm A** dominates or ties all verification arms on both endpoints at $\le B$, the "single `high` pass is wasteful" claim is **falsified** for that model.
