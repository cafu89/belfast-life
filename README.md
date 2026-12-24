# Belfast Life

A private, phone-friendly web app that shows what's on near home (BT6 0GA) this weekend, what's going
on sale soon, shared picks for two people, and local news headlines.

* `pipeline/` – the daily job: fetches events (Ticketmaster, Skiddle, Discover NI, Visit Belfast, council
  and venue sites), cleans and merges them, finds venues on the map, works out drive times, and writes
  `site/data/*.json`.
* `site/` – the app itself (plain HTML/JS, no build step), published with GitHub Pages.
* `.github/workflows/daily.yml` – runs the pipeline every morning and publishes the site.
* `data/overrides.json` (optional) – manual fixes: `{"merge": [[id1, id2]], "split": [[id1, id2]]}`.

Optional keys are stored as repository secrets: `SKIDDLE_KEY`, `ORS_KEY`, and `TICKETMASTER_KEY` (not used for now). A source whose key is missing is skipped.
Logins for the Together tab use Firebase (free Spark plan); see `site/firebase-config.js` and `firestore.rules`.

The shortlist at the top of This weekend is chosen by fixed rules in `site/js/picks.js` (no AI): what suits kids,
how near, the forecast, last chances, and a mix of kinds. Tests: `python -m pytest` (runs `tests/picks.test.mjs` with Node).

Run locally: `pip install -r requirements.txt && python -m pipeline.build`, then serve `site/`.
