# Team research and landing pages

The 100 existing team routes use the same renderer, browser controls, school palette, related links and campaign builder. The existing regular-season and checkpoint studies remain separately labeled. The new explorer uses full seasons including postseason, as distinct from those studies. The text table includes partial and current seasons. The chart includes the current record by default. The checkbox hides it, including when a completed current season is part of the selected range. Last 5, 10 and 20 count verified full seasons, with any current partial season shown separately. Custom ranges respect both endpoints. Summaries count completed seasons only, with wins plus half the ties divided by games played. Shortened seasons are counted at their actual length. The selector filters in the browser and creates no URLs, requests, accounts or cookies.

The projection includes up to three recent finals and three scheduled games per team. Landing pages use the same bounded samples, deduplicating meetings by sport, date and school pair. Each column shows three games and up to nine more. Featured discoveries favor comparisons, verified headline values, near-term fixtures, freshness and the exporter’s ordering. Each team and discovery category appears at most once. The homepage reserves space for both sports. The selection uses only the package and never depends on the render clock.

The optional completion field identifies a verified football postseason loss with full schedule coverage and no open or unresolved fixtures. The exporter retains uncertain seasons as current or partial. Deploy the compatible reader before producing packages with the new field. RESEARCH_ALL=1 extends browser validation to the full roster. All timestamps with verified kickoff precision use Mountain time. Times without confirmed precision show TBD. A future signup belongs after the related research section, keyed by sport and school slug. No capture form, email handling or signup script is present.

## Review and validation

Run these commands from the website root with Python 3.12, Node 22 or later and Chrome.

    python tools/site/render.py
    python tools/site/render.py --check
    python tools/site/test_publication.py
    python tools/site/test_team_research.py
    python tools/site/browser_research.py

For a replacement, run python tools/site/research_publish.py candidate.json previous.json new-dist using the two bounded projections. Use a new destination and set TEAM_RESEARCH_INPUT to its assets/team-research.json for verification. RESEARCH_DIST selects the directory for browser testing. Only dist is eligible for publication. Keep raw data and private calculations in SportsNerd.

## Scheduled research reconciliation

The website runs research.yml at minute 17 every six hours UTC. A run must be scheduled on main with the approved SHA and WEBSITE_RESEARCH_ENABLED=true. There is no incoming dispatch or manifest input. The private refresh hook writes only a bounded regional envelope. It requires its own deployment and permission review.

The reader obtains only the approved object at `gs://sportsnerd-b731f-production-snapshots/website/team-research.json`. It reads metadata, pins the download to that generation, checks the exact size and the storage transport checksum, and derives the manifest locally. The manifest binds the storage generation, source snapshot version and generation, size and SHA-256. The receiver validates the inner projection SHA-256 and exact 100-team roster and rechecks the generation before staging. The single-media writer must provide the storage md5Hash field. A missing checksum fails closed. The projection can never select a source path or supply HTML, templates or code.

The live public package provides the comparison baseline. Unchanged content stops before rendering, browser tests, artifact upload and deployment. A changed package is rendered from approved source into a fresh directory. Only dist is eligible for upload. The deployment job requires WEBSITE_RESEARCH_PUBLISH=true and the existing github-pages owner review. It reacquires read-only credentials and rechecks the generation, envelope digest, source SHA and live baseline before deploying. All new deployments and source changes remain subject to separate approval.

## Activation requires separate approval

1. Preserve the last good complete artifact, source SHA, public package hash and refresh image and job settings. Merge the private source only after review and merge the website via its protected pull request and verify check. Keep production switches off. Set WEBSITE_RESEARCH_SHA to the actual approved website main merge SHA only after the source is stable.
2. Authorize a single website reader with a five-minute storage token. Set WEBSITE_STORAGE_PROVIDER and WEBSITE_STORAGE_READER in the website repository. Scope the workload identity to the exact approved repository ID 1499439501, refs/heads/main, workflow ref jmnanto/sportsnerd-website/.github/workflows/research.yml@refs/heads/main, approved SHA and schedule event. Grant the reader only storage.objects.get on the exact object. Test denied reads of other objects and denied federation for other refs and workflows. Keep the private snapshot, control and catalog data outside the reader grant.
3. Separately review the existing refresh writer's exact-object grant and the refresh image. Only after approval enable WEBSITE_RESEARCH_EXPORT=1 on the refresh job. Wait for a normal verified refresh and confirm the envelope exists with the expected snapshot pin. Verify that the website reader cannot write it. The private repository needs no scheduled workflow or dispatch credentials.
4. Enable WEBSITE_RESEARCH_ENABLED for a dry run with WEBSITE_RESEARCH_PUBLISH=false and PAGES_PRODUCTION_ENABLED=false. Verify that an unchanged poll produces no artifact. Check the next changed package against all 153 canonical pages, 100 teams, 33 migration mappings, campaign links and current-season calculations. Confirm failure routing for the scheduled workflow and regional extraction warnings separately. The next scheduled poll can recover from a temporary read failure. A missing envelope requires a verified export.
5. If the owner authorizes reviewed content releases, WEBSITE_RESEARCH_PUBLISH may be enabled with the existing github-pages approval gate. Leave manual source releases on pages.yml with its separate production flag, exact SHA and owner review. Unattended deployment needs a separately approved content-only publisher that independently enforces source and artifact provenance. Do not weaken the Pages gate.

## Stop and restore

Set WEBSITE_RESEARCH_PUBLISH and WEBSITE_RESEARCH_ENABLED to false and cancel outstanding research runs. Check the last successful Pages deployment and public package digest. A failed poll leaves the live site untouched. If restoration is needed, restore the known-good source or public package through a website pull request, pass verify, then use the owner-approved SHA-pinned pages.yml procedure and return PAGES_PRODUCTION_ENABLED to false. Keep the app snapshot and scheduler intact. Any refresh image rollback requires separate approval.
