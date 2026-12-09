# DHMM Archive Catalog

The private dashboard lives in `dist/`. It shows Field inventory counts, source-listing coverage, indexed camp and conference events, evidence behind recording matches, and wiki transcript references. `dist/field-inventory.csv` is the downloadable snapshot. The original DHMM Audio Catalog and public scan metadata are in the source checkout.

## Refreshing the snapshot

Put the latest local and public scan inputs in `scan/`. Run `crawl.py albums`, `crawl.py channels`, `crawl_streams.py`, `crawl_extra.py`, and `crawl_podcast.py` with Python 3. Refresh the podcast RSS XML and the Dag Preaching homepage. Index a checkout of the DHMM wiki with `python3 index_wiki.py /path/to/dhmm-wiki`. The latter exports metadata and paths for message transcripts under `Messages` and `FLOW`.

From the Mac, use `find -x . -type f -print0` from the mounted Field volume and save stdout to `scan/field.paths`. Capture stderr in `scan/field-errors.log`. The build can reuse `dist/field-inventory.csv` when the raw scan is unavailable. Run `python3 build_catalog.py` and copy the resulting `field-media-inventory.csv` over `dist/field-inventory.csv`. The catalog builder filters hidden and system paths and works on media extensions. It does not inspect media streams, detect corruption, or deduplicate by fingerprint.

## Matching decisions

The unit of public coverage is an indexed source listing. Cross-platform reposts may represent the same recording. The same source media ID is collapsed where applicable. Distinctive matching titles with one Field candidate and an overlapping event year are marked Matched. Ambiguous exact titles and similar titles are flagged for review. Upload dates are publication metadata. A missing title match is a screening result. The December 2026 Las Piñas camp carries the archive owner's missing confirmation for sessions found in both public formats when the scan has no candidate.

For a reviewed correction, add `verified-matches.csv` with columns `URL,Medium,Status,Evidence`. Use `Have`, `Missing`, or `Review`. The next build reuses those decisions. An exact wiki platform ID confirms transcript coverage. A title-only link stays in review.

Rumble channel requests returned HTTP 403. The dashboard includes extra source references from the wiki, but current availability and untranscribed Rumble uploads still need checking. Sources with unindexed listings are shown in the Sources table. Original catalog rows and unavailable or unpublished titles can be reconciled in a later pass using the supplied PDF and archive-owner records.

## Recovery

Reopen the private ChatGPT Site source repository to recover the dashboard, source metadata, current inventory, and original PDF. The public GitHub archive-catalog branch carries the indexer and reconciliation source. Keep future inventory snapshots and unpublished recordings in private storage.
