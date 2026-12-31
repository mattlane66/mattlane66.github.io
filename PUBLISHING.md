# Preview-first publishing

**The author supplies content; the assistant applies site conventions, renders the actual HTML, and asks for approval before publishing.** No admin login or CMS is required.

## One review, before the first push

This repository is public, including draft branches. Build on an unpushed
local branch. Present the actual page and its relevant navigation privately
at desktop and phone widths. Ask once for permission to publish that version.
Keep the approval, source and preview receipt together outside the repository.
Without approval, stop. After approval, automate the remaining checks and merge
only the checked head. Never infer approval from a receipt or a green build.

## Fast path — plain Notes

**Inactive until the Pages source is GitHub Actions and the repository variable
`NOTE_PUBLICATION_MODE=actions` is set.** Until then use the legacy process below.

1. Read comparable Notes and select up to three genuine related IDs. Write just
   `notes/entries/<stable-id>.json` (one object with required
   `id`, `date`, `title`, `body`, `category`, `related_note_ids`;
   optional immutable `permalink`). Preserve the author's exact prose.
2. Commit locally on current main. Use full SHAs and a new private output
   directory outside the checkout. With the pinned renderer and browser
   dependencies installed, run:

   ```sh
   BASE=$(git rev-parse origin/main)
   HEAD_SHA=$(git rev-parse HEAD)
   python scripts/check_privacy.py --base "$BASE" --head "$HEAD_SHA"
   python scripts/content_release.py build --require-note --private-preview --base "$BASE" --head "$HEAD_SHA" --output "$PREVIEW"
   python scripts/test_content_publication.py --site "$PREVIEW/site" --receipt "$PREVIEW/receipt.json" --engine chromium --screenshots "$PREVIEW/screens"
   ```

   The private build defers external URL requests to the normal checks. Show
   the result for the single review above. Save the printed `Note-Preview:`
   line with the private receipt. Neither is itself authorization.
3. After approval, put that exact line in the final commit message as a
   Git trailer (a separate paragraph). Confirm the commit tree matches the
   private receipt **before** pushing. Push only the reviewed commit; never
   push draft history or the review files. Open the PR. The required
   static-health job independently rebuilds and rejects a missing or changed
   fingerprint. This binds the base, source tree and rendered files without
   downloading or manually transferring the build. No PR label grants approval.

   Require privacy, static-health and browser-smoke on the current head. If
   main moves, rebuild privately against it. Retain approval only if the
   reviewed result (including layout, links and URL) is unchanged and no
   material new risk appears. Refresh the trailer and checks, never force-push.
   Merge only the checked head with an expected SHA. Actions builds main,
   deploys, compares the live bytes and tests live Note navigation. Report
   success only after verification on the merged revision.
4. Other changes, including custom interactive Notes, use the full test lane.
   In Actions mode, derived output is built at deployment; do not rely on a
   committed generated snapshot for live verification.

### One-time activation (administrator)

Merge the architecture PR only after its full regression passes. In repository
Settings → Pages, choose GitHub Actions as the build source. In Settings →
Secrets and variables → Actions → Variables, set `NOTE_PUBLICATION_MODE` to
`actions`. Run **Deploy validated site** on main; verify its entire live receipt
before sending any source-only Note PR. Optionally enable repository auto-merge
for explicitly approved PRs; keep required checks and branch protection.
If this initial deployment fails, disable the variable and restore branch-based
Pages before accepting entry files. Once source-only entries exist, do not
switch back without first producing a reviewed generated snapshot.

## Content types

| Contribution | Where authored | Associated output |
| --- | --- | --- |
| Note | `notes/direct-notes.json` | `notes/index.html`, `notes/n/*/index.html`, `sitemap.xml` |
| Article | `articles/<slug>/index.html` | Home-page Writing links, `sitemap.xml` |
| Case study | Standalone directory such as `nyshex/` | Home-page cases, navigation and sitemap |
| Other page / tool | Appropriate standalone HTML folder | Links, sitemap and relevant assets |

For a Note, use the existing JSON object format: `id`, `date` (`YYYY-MM-DD`), `title`, `body`, `category`. Infer the metadata from the submitted writing and existing Notes. Valid categories: AI & future work; Products & systems; Judgment & knowledge; Writing & craft; Life & learning; Society & institutions. Other optional fields in existing entries may be preserved. The generator derives display text where possible. **Do not manually edit the large embedded legacy Notes dataset.**

## Full and legacy changes

1. Work in a draft branch. No direct writing to `main` merely because an author supplies new content.
2. Generate and verify the candidate:
   ```sh
   python scripts/validate_notes.py
   python scripts/generate_note_pages.py
   python scripts/check_site.py
   ```
3. Preview the same candidate that will be merged, both in the browser and on mobile. Locally:
   ```sh
   python -m pip install playwright
   python -m playwright install chromium
   python scripts/preview_content.py --base origin/main
   ```
   Open `publication-preview/index.html` to view screenshots. Unzip `publication-preview/site-preview.zip`, change into the extracted site folder, run `python -m http.server 8000`, then open `http://localhost:8000/` for a navigable actual HTML site. Root-relative assets do not work reliably when opening an HTML file via `file://`. Remote fonts and external images still depend on network access.
4. After the single private review and approval above, a same-repository PR automatically runs the **Publication preview** workflow against its pinned source commit. It attaches screenshots and the HTML bundle as a GitHub Actions artifact (a downloadable preview, **not** a hosted preview URL). In ChatGPT, provide the preview directly as artifacts whenever possible. If the generated output is already committed, the preview succeeds without changing any branch. Otherwise it stages a generated candidate on a separate `publication-generated/pr-<number>/<source-sha>` branch, reports the candidate commit and tree in its job summary, and fails the publication gate until an authenticated author adopts that exact tree. Fork-origin PRs are excluded from this write-capable workflow. See the handoff below.
5. Compare against the private review. Rebuild on drift and stop for a new decision only if the reviewed result or material risk changes.
6. Merge **source plus all generated static HTML and sitemap changes** so branch-based GitHub Pages publishing sees the final page from the actual merge commit. The main-branch check asserts generated outputs are in sync instead of committing post-merge. Verify the live page, sitemap and navigation afterwards.

**Link integrity is a publication requirement for all content types.** The Sitewide link audit must pass on the final candidate; it inventories local and external destinations separately from trusted mouse/touch activation. Review its reports for conditional UI states not reached by automation, third-party access restrictions, and any newly missing links. Coverage includes Chromium, WebKit and Firefox desktop navigation, plus Chromium and WebKit touch navigation at phone widths. These are browser-engine tests, not physical-device certification; Firefox mobile emulation is not supported by Playwright. Keyboard-only skip links must work from keyboard focus. Do not waive failed visible-link activation checks. The existing Site health workflow also runs the local link inventory and representative Notes browser navigation. After merge, the Sitewide link audit's live-publication job compares nine public files to the merged revision and exercises the real public Notes pages using desktop and touch input. It deliberately mocks external destinations during activation tests; the external HTTP inventory is separate. Before declaring publication complete, review this job and any relevant article or tool navigation on the public site. External sites may subsequently move or restrict access; no test can guarantee their future availability.

For articles and cases, inspect the existing design language and ensure that a new page is discoverable from the home page. Check captions, figures, tables, mobile overflow and any external links. Long articles must be scrolled in the HTML preview; screenshots alone are insufficient.

## Why generated files must travel with the approved merge

GitHub documents that commits made by a workflow with its default `GITHUB_TOKEN` do **not** trigger a GitHub Pages build. The previous Notes generator wrote to `main` after a user's commit, creating a risk of generated content not reaching the live site. A preview workflow that commits generated output directly to a PR also triggers approval-required pull-request workflows under GitHub's automation-token rules. To avoid that cycle, the preview workflow stages generated output away from the PR and never changes its head. An authenticated author adopts the complete candidate; ordinary pull-request checks then run against that exact commit. The main-branch generator workflow checks that generated files match their sources; it never makes a follow-on bot commit.

### Generated-candidate handoff

Prefer generating and committing the static output together with the source before opening a PR when local execution is available. Otherwise, after the preview stages a candidate:

1. Read the candidate commit, tree, source SHA and ref from the preview run's job summary. Confirm the PR is open, the source SHA equals its current head, the candidate has exactly that parent, and the diff contains only generated output (`index.html`, `notes/index.html`, `notes/n/`, `sitemap.xml`, `planning-tools/index.html`). Reject a stale or unexpected candidate; do not use force-push.
2. From an authenticated Git session, fetch the staged ref, check out the PR branch at the verified source SHA, cherry-pick the candidate, and verify the resulting tree equals the candidate tree before pushing. With the GitHub connector, create a commit with the verified generated tree and the current PR head as its parent, then advance the PR branch with an expected-head lease. The actor updating the PR must use authenticated repository access rather than the preview workflow's `GITHUB_TOKEN`.
3. All normal PR checks must pass on the resulting candidate; the preview now detects no generated differences and makes no new commit. Compare the preview artifacts from this exact revision with the approved private preview. Do not use the intentionally failed source-only preview or an older successful check as final release evidence.
4. Merge the fully validated candidate and verify live publication. Retain the staging ref until the handoff is verified; it can then be deleted through authenticated repository access.

This design requires no additional repository secret, no change to branch protection, and no workflow-approval bypass. A staging failure or an actual validation failure must remain visible.

**Privacy warning:** This is a *public repository*. A draft branch or PR is not private: unpublished manuscript text placed on GitHub may be visible before the homepage changes. For confidential drafts, prepare and inspect a local ChatGPT HTML preview first and commit only with informed approval.

## Related thinking links

Each Notes build refreshes up to three **Related thinking** links on individual
Note pages. `scripts/related_notes.py` contains an intentionally small set of
editorially checked pairs and a strict lexical fallback for legacy Notes.
A shared category or vague topical resemblance never creates a link.
Newly authored Notes require an explicit relevance review, not an algorithmic
guess; an empty reviewed list prevents speculative lexical links. The generated links also
appear in the existing Notes modal without changing filters or Starred.

**Every time a new Note is published:** review its meaning alongside the
existing archive. If one to three genuinely related Notes exist, put their
stable IDs in its `related_note_ids` array in `notes/direct-notes.json`, e.g.
`"related_note_ids": ["shaping-a-buildable-path-20261019"]`.
Do not fill these slots just to increase linking. Set
`"related_note_ids": []` when there is no convincing relationship.
**The field is required on every directly authored Note:** a missing field
fails validation, so the review cannot accidentally be skipped. The generator
creates reciprocal links on older Notes automatically, subject to the three-link
display cap. Newly reviewed links take precedence over existing suggestions.

`scripts/validate_notes.py` checks the shape of the author-supplied list;
`scripts/test_related_notes.py` checks every generated page, destination,
and repeated generation of interactive custom pages. A missing, deleted,
duplicate, self-referential, or malformed editorial destination must fail
the build—not become an invented or broken link. The browser smoke test
also clicks a related-note link inside the existing Notes modal at desktop
and mobile widths. Keep reviewed pairs tied to stable Note IDs rather than
mutable titles.
