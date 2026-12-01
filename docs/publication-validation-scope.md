# Change-scoped publication validation

Branch protection remains intact. Every publication retains the required privacy, static-health and browser-smoke checks, publication preview, sitewide destination checks, and post-deployment byte verification. The required browser smoke job retains its name and tests the homepage plus affected article or Note pages on desktop and phone for proven local releases. Affected Notes also exercise the archive; unrelated spatial audio playback runs only on full regression. The no-JavaScript archive inventory invariant and all static checks remain on every release. Unknown or shared changes run the complete original browser smoke suite, including newly added articles. The expensive browser navigation matrices scope their work only when the diff proves a content-local change.

| Verified change | Page link activation (five browser/device modes) | Archive card activation |
| --- | --- | --- |
| Article-local | Homepage and affected articles | Not applicable: archive and shared code unchanged |
| Note-local | Homepage and affected Note pages | Affected cards plus representative regression paths on all three engines; every card if routes cannot be resolved |
| Shared, mixed, deleted, unknown, manual or weekly | Full page suite | Full 12-shard archive suite |

The article proof requires an ancestor base, only changed article HTML plus optional homepage/sitemap, plain-text article cards within the known panel, and exact preservation of unrelated homepage and sitemap bytes. New articles must have a card and sitemap entry. Local assets and unusual card markup conservatively trigger full regression. The Note proof reconstructs the shared homepage/archive from the base shells using candidate data, includes download dependents and checks sitemap changes against affected routes. More than 20 pages or any unrecognized scope uses full regression. All jobs classify from the actual checked-out candidate; never trust PR labels.

The full regression runs on infrastructure changes, weekly and on manual dispatch. The live-publication job verifies exact changed article/Note/Markdown bytes and the homepage/sitemap. Public Notes browser tests remain for Note and full releases. An article-local release does not retest unrelated live Notes.

Required checks keep their names and protections. Do not equate deliberately inapplicable tests with successful execution. Review logs and preview interactions for the changed content; arbitrary article-specific controls require dedicated behavioral tests where warranted. The separate recovery workflow retries at most once for a current same-repository PR after a partial cancellation or a clearly identified runner/browser-installation failure. It never executes candidate code, retries genuine test failures, or bypasses required checks. Uncertain failures require inspection.

Rollout: this infrastructure PR runs full regression; verify representative article, Note and fallback scope receipts with real browser jobs before declaring the optimized pipeline proven. 
