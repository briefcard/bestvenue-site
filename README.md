# BestVenue.ai website

Static site served by Render from `public/`. No build step on Render.

- `public/` — the built site (what visitors see). Rebuilt by Claude from `source/` and pushed here.
- `source/` — the generator (`build.py` + templates). Build: `BV_SUBMIT_URL=<Apps Script web app URL> BV_SUBMIT_SECRET=<SITE_TOKEN> python3 build.py`
- Forms post to the Apps Script backend in the "BestVenue.ai Network (MTW)" sheet owned by info@bestvenue.ai.
- `SITE_TOKEN` is public by design (it only allows new planner leads and venue sign-ups). Never put `SHARED_SECRET` or any API key in this repo.
