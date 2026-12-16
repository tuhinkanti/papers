# TraceCR human assessment

Open **Rater-A.html** in a desktop browser. The file contains the original review comments, the exact diff received by each reviewer, and selected base and head source lines. It works offline. Give the rater only this HTML file. The organizer and machine-panel files reveal author or arm information.

Start with one PR. Choose **Inspect source** under a comment, then **Assess claim**. For a supported failure, choose its priority, describe the trigger and impact, and click a source line. **Cite line** also attaches the selected file, revision and line number. Mark all comments that identify this same failure in that assessment. If a comment alleges two different failures, create two assessments and select that comment on both.

Choose **insufficient evidence** if a material fact is missing. **Skip** defers a comment without assigning a judgment. The progress header counts comments. One assessment can cover several comments. Export at any point and keep the downloaded JSON. **Import ratings** resumes work in another browser or a later packet version. Download a copy before changing devices or clearing browser storage. A given rater should continue using their own export.

## Organizer commands

From this directory, refresh the packet from original local inputs.

```sh
python3 build.py
```

The builder checks receipt identities and pinned packet hashes. It includes available real findings from pending live cases, even when another arm or machine judge is outstanding. Source excerpts augment the frozen review diff and come from the recorded commits or byte-verified Git blobs. The source view identifies omitted or clipped evidence. A bounded source view may leave details of repository behavior unknown.

The latest **organizer.json** records each original PR, stratum, reviewer, arm, receipt digest, original comment identifier, cost and evidence provenance. Its **counts** object gives the current coverage by stratum. The **versions/** directory retains prior packet and key pairs. Refreshes preserve previously visible comments and cited source lines. A changed or removed prior comment stops the build for inspection.

Validate and score an actual downloaded export with a new output filename.

```sh
python3 score.py /path/to/TraceCR-human-ratings.json --out human-results-01.json
```

The command also works without `--out` and prints JSON. It verifies the export’s packet version, comment roster, distinct behavior identities, source quotations and file/revision/line assignments. A submitted older version can be compared against the expanded packet while newly added comments remain open. The input export remains the original evidence of the human rating.

Results include per-comment status, distinct behavior-to-comment mappings, confirmed P0/P1 counts, policy spend, gains and losses. Within a PR, two comments about the same assessed behavior earn one catch for a policy. Open, skipped and draft comments exclude their affected reviewer triplet from the paired human estimate. A completed insufficient-evidence judgment earns no confirmed credit and appears separately. Empty completed reviews still contribute their full spend. The common-roster output restricts each model to the same cases. The report identifies every exclusion so a partial export cannot be mistaken for a fully rated cohort.

```sh
python3 -m unittest test_score -v
```

The optional `test_browser.cjs` uses a locally installed Playwright Core and Chromium. Its real-packet check only navigates the form. All simulated answers use a disposable synthetic fixture.
