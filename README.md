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
