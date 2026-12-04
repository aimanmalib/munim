# 0010: Self-contained approval desk, CI and Pages, the name "Munim Payments Desk"

Date: 2026-12-04 · Status: accepted

## Context
The desk pages linked the slip photo and voice notes with `../data/inbound/…`. That works from a clone but breaks (404) the
moment `site/` is served on its own, which is how GitHub Pages publishes it. The pages also had no favicon or social card, and
another public repository already uses the bare name "Munim".

## Decision
- `munim desk` (via `munim/site_assets.py`) copies every inbound file a case shows into `site/media/`, removes stale copies,
  and writes `favicon.png` / `favicon.ico` from the brand logo and `og.png`, a 1200×630 crop of the real desk screenshot.
  `og:image` is absolute (`[site] base_url` in `config/munim.toml`); sizes and sources live in the same section.
- `scripts/shoot_desk.py` serves `site/` alone over HTTP and fails on any 4xx/failed request, a slip that does not decode, or a
  missing voice note; it adds a Chromium 1440 px pass to the WebKit ones and re-crops `docs/img/desk-top.png`.
- `.github/workflows/ci.yml` runs the offline suite (`MUNIM_OFFLINE=1`, no secrets). `pages.yml` uploads `site/` with no build
  step and skips itself while the repository is private, so it never shows a red run before Pages is switched on.
- Public name: "Munim Payments Desk" (README title, desk title, form draft).

## Rollback
Revert the commit; the desk renders as before with `../` links (fine from a clone, broken on Pages).
