# SportsNerd website

SportsNerd helps college sports fans research team records, historical starts and rivalries. The canonical production origin is `https://getsportsnerd.com`.

## Review locally

Run these commands from this checkout with Python 3.10 or later. The renderer uses the Python standard library.

```text
python tools/site/render.py
python tools/site/render.py --check
python tools/site/test_publication.py
python -m http.server 8765 --bind 127.0.0.1 --directory dist
```

Open http://127.0.0.1:8765/. The review checkout includes the 33 mapped destinations, two searchable sport directories and a methodology page. Team search filters the existing HTML links on-device, and the directories remain browseable with JavaScript off. The Alabama page exercises the featured discovery component using an existing published result. The fresh BYU, Alabama and Duke pilot extracts belong to Batch 2.

## Publication boundary

Only the generated contents of `dist/` are eligible for a separately approved Pages publication. **Do not merge this source layout into the current main/root Pages publish source as a deployment shortcut.** Before cutover the owner must approve the output-only publishing method, for example a GitHub Pages artifact containing just `dist/`. The existing Pages configuration remains in place during Batch 1.

The renderer permits named local assets and emits HTML, sitemap, robots rules and the custom domain marker. Tests check the output, same-origin navigation, secret and private identifier markers, and missing or unexpected files. Do not add private material to this public Git repository, even to files excluded from the deploy artifact. Git history is public.

The checked-in research inputs are bounded reviewed aggregates and editorial copy from the existing website. The website renderer works without source credentials, private analytics, provider access or the Nerd Notes delivery system. For future refreshes, an authorized private extraction should pin the snapshot/catalog pair, recompute the evidence and export only the approved headline, small display aggregates, sample, scope, date and attribution. Keep provider identifiers, private evidence, raw schedules and databases, secrets and account data on the private side. Approve the reviewed export and generated diff before publishing.

## Migration and Search Console

The complete 33-route mapping is in [migration.json](tools/site/content/migration.json). The mapped paths on Southeast Adventures lose their `/sportsnerd` prefix on the new site. Privacy, terms and support remain live on the corporate site for existing app users.

```text
python tools/site/render.py --redirect-preview
python tools/site/render.py --redirect-preview --check
```

The 30 generated pages in `.redirect-preview/` are for review, outside the site artifact. If later served by the existing static corporate host, they return HTTP 200 with an immediate meta refresh, canonical to the destination and a normal link. A true 301 or 308 needs separate routing on the old host.

1. Confirm GitHub Pages DNS and certificate readiness, Enforce HTTPS, and apex, www and HTTP behavior on the intended custom domain.
2. Verify the new domain separately in Search Console. Preserve verification of Southeast Adventures. Record the old paths and their indexing and traffic baseline when available. Skip the domain-wide Change of Address tool because only one section moves.
3. Review all new pages on the intended HTTPS host, including their status, canonical tags, assets, links and calculator behavior. Confirm all three legacy endpoints still work. Record the previous publication revisions.
4. After owner approval, apply the mapped redirects only to the old research and product URLs. Keep the corporate site intact. Update the two sitemaps, submit the new sitemap, and validate old and new URL pairs. Restore the recorded corporate revision if a redirect or destination fails.
5. Monitor selected canonicals, indexed pages, impressions, clicks and CTR by page type and school. Keep legacy redirects crawlable. Start Apple attribution with a small number of campaign links by page type, after the owner creates them. No tracking is added by this batch.

## Batch 2 evidence and output-only deployment

The pilot pages use a bounded public extract checked on December 16, 2026. BYU’s sums are 161 points of margin over six home games and 34 over six road games. Compute the per-game difference before rounding. Alabama’s chart reads the existing reviewed regular-season results, including the 10–0 shortened 2020 regular season. Duke’s sequence stores only chronological win/loss outcomes from the verified closed 39-game season and the two streak endpoint labels. The streak starts at game 7 and ends at game 22. No provider identifiers, full box scores or private evidence are required to render the site.

The [Pages workflow](.github/workflows/pages.yml) builds and tests on a PR or manual request, then packages only `dist/`. The deployment job requires the official repository, a manual dispatch from `main`, explicit production selection, the exact approved commit SHA, and a repository Actions variable `PAGES_PRODUCTION_ENABLED=true`. Production publication is disabled during review. The workflow must exist on the default branch before GitHub exposes its manual run button.

### Owner-approved cutover only

1. Review the final commit and site. Before merging, in **Repository Settings → Environments → github-pages**, restrict deployments to `main` and set the owner as required reviewer before enabling production. If the owner is the only reviewer, keep self-approval available. Leave the production variable absent or false through review.
2. In **Repository Settings → Pages → Build and deployment → Source**, change **Deploy from a branch** (currently `main` / root) to **GitHub Actions**. Retain `getsportsnerd.com` as the custom domain and confirm DNS, certificate and Enforce HTTPS. Switch the source before merging any website source into main. Then merge only after owner approval. Coordinate the source switch, merge and first approved workflow run so the host is not left between sources.
3. Set `PAGES_PRODUCTION_ENABLED=true` only for a separately authorized publication. Run **Verify and publish SportsNerd Pages** on `main`, select production, enter the full approved SHA and approve the `github-pages` deployment. The deployment downloads the artifact from that same successful run.
4. Verify all destination URLs on the new host, including the public legal/support pages, canonical URLs, HTTP status and App Store links. Only after separate cutover approval should the corporate site publish its legacy redirect pages. Retain the old legal/support URLs, HTTPS and corporate site. Submit the new sitemap and inspect key URLs in Search Console.
5. Disable production publication after the authorized rollout if no additional run is planned. If rollback is needed, restore the known-good corporate pages before removing any working destination. Redeploy a previously approved artifact or restore the original Pages source and revision as applicable.

## App Store imagery

The screenshot revision is the public US [SportsNerd 1.2 iPhone listing](https://apps.apple.com/us/app/sportsnerd-stats-data/id6842150022), released December 16, 2026. Images on the web pages use Apple's public WebP derivatives at their delivered 600 × 1304 dimensions. The table records the immutable Apple artwork IDs used for review.

| Website use | App Store position and artwork | Apple artwork ID |
| --- | --- | --- |
| Homepage hero and main social card | 1 · SN-1 · My Teams | d3cab5ca-b3b8-f3d8-3ba7-347d388cecb9 |
| Matchups guide | 2 · SP-2 · Matchups | 3f1cbb2a-652d-583b-5345-c0e585a29f5a |
| Season Comparisons guide | 3 · SN-3 · Trends | c496c995-d218-43e6-39a9-11ba6f7c189c |
| Main social card | 4 · SN-4 · Nerd Notes | bced89c3-1aa8-362c-c966-516572dbdc36 |
| Time Machine guide and historical-starts article social card | 7 · SN-7 · Time Machine | f55f64da-c859-9084-f4c9-3c35f0e19d5e |

The two landscape JPEG social cards place complete approved screenshots next to SportsNerd website copy. The public 1.2 carousel has no Stats Lab screenshot. The guide uses its existing HTML description without a screenshot.
