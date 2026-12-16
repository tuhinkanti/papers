# Wave-1 Independent Human Audit — Rater Instructions

Thank you for rating these four blinded packets (**120 items total**, ~2.3 hours across all four packets). Each packet is a single self-contained HTML file that runs offline in any browser and auto-saves progress to your browser's `localStorage`. You can pause after any item, export a draft backup anytime, and export your final JSON with one click when finished.

## Packet Overview

| Packet | File (use your assigned `RaterA` or `RaterB` file) | Items | Est. Time | What you judge |
|---|---|---:|---:|---|
| **Packet 1** | `Packet1_TraceCR_Top2_{RaterA,RaterB}.html` | 30 | ~45 min | **2-step lock:** (1) Validity (`valid defect` / `valid minor suggestion` / `incorrect` / `insufficient evidence`) + Priority (`P0–P3`) on pinned PR code; (2) after locking all 30 Step-1 judgments, compare against the proposed reference (`same issue` / `different issue` / `uncertain`). |
| **Packet 2** | `Packet2_TraceCR_CleanTax_{RaterA,RaterB}.html` | 24 | ~30 min | Classify blinded AI comments on merged PRs (`TRUE_DEFECT` + `P0–P3`, `NITPICK`, `FALSE_POSITIVE`, or `INSUFFICIENT_EVIDENCE`). |
| **Packet 3** | `Packet3_Synthetic_JudgeAudit_{RaterA,RaterB}.html` | 32 | ~30 min | Grade reviewer findings (`catch` / `miss`) against a frozen witness-specific cross-file target rubric. |
| **Packet 4** | `Packet4_RealBug_Exactness_{RaterA,RaterB}.html` | 34 | ~35 min | Compare a generated candidate question against an independently verified historical bug target (`exact` / `partial` / `absent`). |

## Core Blinding & Independence Rules
1. **Work independently.** Do not compare notes with the other rater until both final JSONs are submitted to the organizer.
2. **Use only pinned revisions and embedded evidence.** When opening GitHub links in Packets 1–2, inspect the pinned commit/compare view—avoid later commits, PR review threads, or subsequent fix PRs.
3. **Do not reverse-engineer models or arms.** Item IDs and order are independently randomized for Rater A and Rater B; no model names, effort tiers, or prior judgments appear in your files.
4. **Packet 1 note (overlap with prior 17-item audit):** Packet 1 includes 17 observations previously audited by one rater alongside 13 additional observations, presented in a fresh randomized order for clean two-rater scoring. Please judge all 30 fresh without consulting prior notes.
5. **Priority scale (Packets 1 & 2):**
   - **P0 (Critical):** Widespread outage, catastrophic data loss/corruption, or critical security exploit.
   - **P1 (Major):** Credible scenario breaks major user-facing functionality, data integrity, or security.
   - **P2 (Material, limited):** Real behavioral failure with narrower scope or edge-case trigger.
   - **P3 (Minor defect):** Concrete wrong behavior with minor impact.
   - **N/A:** Required for non-defect choices (`valid minor suggestion`, `NITPICK`, `incorrect`, `FALSE_POSITIVE`, `insufficient evidence`).

## How to Submit
1. Enter your name/initials and date in the sidebar.
2. Complete every item (a `✓` appears on each numbered button). In Packet 1, lock Step 1 to reveal Step 2, then complete Step 2.
3. Click **Export final ratings** to download `<PacketName>_Rater{A,B}-final.json` and send the 4 final JSON files to the organizer.
