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

## Production activation requires separate approval

1. Review the two source changes. Verify the live initial release including assets/team-research.json using the existing SHA-pinned pages.yml and its approval gate.
2. Keep PAGES_PRODUCTION_ENABLED false after that publication. Pin the approved public main SHA in WEBSITE_RESEARCH_SHA. Restrict WEBSITE_RESEARCH_ACTOR to the designated automation identity. Set WEBSITE_RESEARCH_ENABLED only after approval. Keep WEBSITE_RESEARCH_PUBLISH false for the first dry run. The private repository has a separate exporter SHA and permissions.
3. Verify the dry-run artifact, failures, alerts, actual usage and recovery. Production currently has a required github-pages reviewer. Unattended operation needs an owner-approved Pages protection design that distinguishes routine content from source releases. Keep the current gate until that decision. Do not bypass it. Enable WEBSITE_RESEARCH_PUBLISH only after that change is approved and verified.
4. The routine workflow accepts only the reviewed projection, verifies its digest, checks the previous public state, renders a fresh complete artifact and runs publication and browser checks. Authenticated source, actor and protected branch checks are required. All production workflows share a non-canceling concurrency group. Recheck the live digest and approved main SHA just before deployment. Routine changes never modify source, templates or logic.
5. Preserve the current site on failure. Use GitHub Actions failure notifications on the owner account and verify that failures reach the owner before activation. No custom success notifications. A successful next reconciliation can recover from a failed run. Observe a 30-day operating period including a correction, a delayed snapshot and an unchanged run before expanding.

## Rollback

Turn off WEBSITE_RESEARCH_PUBLISH and WEBSITE_DISPATCH_ENABLED. Cancel any queued publication, verify the last successful Pages deployment and recover its complete artifact. For a source rollback use a reviewed revert on main and the existing manually approved, SHA-pinned Pages workflow. For a content rollback restore the prior approved projection on a reviewed branch and use the same manual process. Confirm the live 153 URLs, 33 mapping destinations, 100 team pages and all campaign links. Reconcile the verified database before restoring automation. Never overwrite the production snapshot pointer to roll back website content.

## Expansion

Add approved team identities and route mappings to the private extraction list and public validation map. Verify actual coverage, school display names, vacaturs and sport identifiers individually. Keep historical research on its original canonical route. Allow only bounded derived season totals and recent game excerpts. Establish per-team editorial and completeness tests before extending the release allowance. The current identity map is limited to the 100 approved team routes.
