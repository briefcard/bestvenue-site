# BestVenue.ai website

**Read [ARCHITECTURE.md](ARCHITECTURE.md) first.** It maps how this site (bestvenue.ai) and the backend (api.bestvenue.ai, repo `bestvenue-api`) work together.

Static site served by Render from `public/`. No build step on Render; a push to `main` goes live in a minute or two.

- `public/` — the built site (what visitors see). Rebuilt from `source/` and pushed here.
- `source/` — the generator (`build.py` + templates). Build: `BV_SUBMIT_URL=https://api.bestvenue.ai BV_SUBMIT_SECRET=<SITE_TOKEN> python3 build.py`
- Every form and live page calls the backend at `https://api.bestvenue.ai` (Node + Postgres on Render). Since 2026-12-04 nothing reads the old Google Sheet or Apps Script.
- To refresh the list pages' venues, also set `BV_BUILD_TOKEN` (the same value as `BUILD_TOKEN` in Render). It's private. Without it the build uses the cached copy.
- Venue photos: `source/photos.py` names, sizes and describes them. `BV_DIRECTORY=<file>` publishes the photos listed in that file with a credit. Keep that file out of this repo, which is public.
- `SITE_TOKEN` is public by design (it only allows new planner leads and venue sign-ups). Never put `SHARED_SECRET` or any API key in this repo.
- Venue directory (`source/directory.py`): `BV_DIRECTORY=<path to the API repository>/src/data/site_directory.json` adds Browse Miami venues, a page per venue and the homepage section. The file is private and stays out of this repo; its photos are already in `public/media/venue/`.
