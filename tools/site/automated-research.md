# Team research pilot

The two existing BYU routes use the same renderer, browser controls, school palette, related links and campaign builder. The existing regular-season and checkpoint studies remain separately labeled. The new explorer uses full seasons including postseason, as distinct from those studies. The text table includes partial and current seasons. The chart and summaries use only verified complete seasons, with wins plus half the ties divided by games played. Shortened seasons are counted at their actual length. The selector filters in the browser and creates no URLs, requests, accounts or cookies.

The current projection has two teams, three recent finals and at most three scheduled games each. All timestamps with verified kickoff precision use Mountain time. Times without confirmed precision show TBD. A future signup belongs after the related research section, keyed by sport and school slug. No capture form, email handling or signup script is present.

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

Turn off WEBSITE_RESEARCH_PUBLISH and WEBSITE_DISPATCH_ENABLED. Cancel any queued publication, verify the last successful Pages deployment and recover its complete artifact. For a source rollback use a reviewed revert on main and the existing manually approved, SHA-pinned Pages workflow. For a content rollback restore the prior approved projection on a reviewed branch and use the same manual process. Confirm the live 153 URLs, 33 mapping destinations, two team pages and all campaign links. Reconcile the verified database before restoring automation. Never overwrite the production snapshot pointer to roll back website content.

## Expansion

Add approved team identities and route mappings to the private extraction list and public validation map. Verify actual coverage, school display names, vacaturs and sport identifiers individually. Keep historical research on its original canonical route. Allow only bounded derived season totals and recent game excerpts. Establish per-team editorial and completeness tests before extending the release allowance. The current strict identity map is deliberately limited to the two BYU pages.
