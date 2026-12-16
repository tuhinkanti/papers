# Independent Code Review Audit — Instructions for Rater B

Thank you for helping with this blinded code-review audit! There are **4 self-contained HTML packets** (**120 items total**, ~2–2.5 hours across all four). You do not need to do them in one sitting — you can do one packet at a time, or even split a single packet across sessions.

---

## Step 1: Download the 4 HTML files (important!)

**Do not open the `.html` files in Google Drive preview** (Drive preview blocks the interactive buttons).

1. Download these 4 files to your computer:
   - `Packet1_TraceCR_Top2_RaterB.html` (30 items, ~45 min)
   - `Packet2_TraceCR_CleanTax_RaterB.html` (24 items, ~30 min)
   - `Packet3_Synthetic_JudgeAudit_RaterB.html` (32 items, ~30 min)
   - `Packet4_RealBug_Exactness_RaterB.html` (34 items, ~35 min)
2. Double-click any downloaded `.html` file to open it in **Chrome, Safari, Firefox, or Edge** (works completely offline).
3. Your progress auto-saves in your browser (`localStorage`), and you can click **Export draft** anytime as a backup.

---

## Step 2: What you judge in each packet

| Packet | Items | Est. Time | What you are judging |
|---|---:|---:|---|
| **Packet 1** (`Packet1_TraceCR_Top2_RaterB.html`) | 30 | ~45 min | **2-step lock:** First, judge whether each AI comment is a `valid defect`, `valid minor suggestion`, `incorrect`, or `insufficient evidence`, plus priority (`P0–P3`, or `N/A` for non-defects). After completing and locking all 30 Step-1 items, Step 2 unlocks so you can judge whether it matches the proposed reference (`same issue` / `different issue` / `uncertain`). |
| **Packet 2** (`Packet2_TraceCR_CleanTax_RaterB.html`) | 24 | ~30 min | Judge blinded AI comments on merged PRs as `TRUE_DEFECT` (with `P0–P3`), `NITPICK`, `FALSE_POSITIVE`, or `INSUFFICIENT_EVIDENCE`. |
| **Packet 3** (`Packet3_Synthetic_JudgeAudit_RaterB.html`) | 32 | ~30 min | Judge whether a reviewer's finding caught (`catch`) or missed (`miss`) the specific cross-file bug described in the rubric. |
| **Packet 4** (`Packet4_RealBug_Exactness_RaterB.html`) | 34 | ~35 min | Compare a candidate review question against a verified historical bug target (`exact` / `partial` / `absent`). |

### Priority scale (Packets 1 & 2)
- **P0 (Critical):** Widespread outage, catastrophic data loss/corruption, or critical security exploit.
- **P1 (Major):** Credible scenario breaks major user-facing functionality, data integrity, or security.
- **P2 (Material, limited):** Real behavioral bug with narrower scope or an edge-case trigger.
- **P3 (Minor defect):** Concrete wrong behavior with minor impact.
- **N/A:** Use for non-defects (`valid minor suggestion`, `NITPICK`, `incorrect`, `FALSE_POSITIVE`, `insufficient evidence`).

---

## Step 3: Blinding rules (please follow strictly)

1. **Work independently.** Don't compare notes with the organizer or other raters until your final JSONs are sent.
2. **Stick to the pinned commit.** In Packets 1–2, if you click a GitHub link, only inspect the pinned commit/diff — **do not** look at PR review comments, later commits, or follow-up fix PRs.
3. **If you can't tell from the pinned code, mark `insufficient evidence`** rather than guessing.

---

## Step 4: Export and send back

1. Enter your **name/initials** and **date** in the sidebar of each packet.
2. Finish every item (each numbered button will show a `✓`; in Packet 1, finish both Step 1 and Step 2).
3. Click **Export final ratings** in each packet to download:
   - `Packet1_TraceCR_Top2_RaterB-final.json`
   - `Packet2_TraceCR_CleanTax_RaterB-final.json`
   - `Packet3_Synthetic_JudgeAudit_RaterB-final.json`
   - `Packet4_RealBug_Exactness_RaterB-final.json`
4. Send the 4 `-final.json` files back to the organizer (email, Slack, or Drive).

*(If you are splitting packets across multiple raters — e.g., one person takes Packets 1–2 and another takes Packets 3–4 — just make sure each packet is completed by one person and send back the corresponding `-final.json` file.)*
