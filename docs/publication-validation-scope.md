# Publication validation scope

Every release retains the static site checks, privacy checks, preview rendering, sitewide destination checks, all archive card tests across Chromium, WebKit and Firefox, and live deployment verification. Only the expensive full-page browser matrix can narrow its sources. All five browser/device combinations still run.

A note-local release requires an ancestor base SHA, an allowlisted diff with no missing files, a changed Note or Note data, and exact reproduction of the candidate homepage and archive using the base revision's shared shells and candidate Note data. Unknown paths, shared code changes, missing evidence, removed files, or more than 20 affected Note pages trigger the full suite. The targeted source set includes the homepage, all changed generated Note pages, and Notes referencing changed downloadable Markdown. Manual and weekly scheduled audits run the full suite. Post-merge verification hashes the changed Note pages and Markdown against the deployed public response.

The scope is printed in each job's logs. Do not treat skipped tests as passed. This change itself must run the full regression suite. Before rollout, verify both targeted and fallback paths with real browser jobs and confirm that publication gates remain required.
