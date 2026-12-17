# Recipes

Plain-English setups and the settings that produce them. Settings go in `settings.json` in the config folder, environment variables go in the container environment or `.env`. Both are described by [`schema/settings.schema.json`](../schema/settings.schema.json) and [`schema/env.schema.json`](../schema/env.schema.json). Every key is optional and a missing key keeps its default.

Changes to `settings.json` and env vars apply when the container is recreated (`docker compose up -d`). Recreating starts the schedule again, so check first in a one-off container that reads the same files and starts nothing:

```
docker compose run --rm --no-deps --entrypoint python simklarr -m simklarr --validate
docker compose run --rm --no-deps --entrypoint python simklarr -m simklarr --dry-run
```

Inside a running container the same checks are `docker exec simklarr python -m simklarr --validate`.

## Before any recipe

Four things are done in the web UI, not in a file: signing in to Plex (or setting `PLEX_TOKEN` and `PLEX_BASEURL`), connecting Simkl, choosing Simkl as the provider on the Config page, and picking the Plex user on the Users page. `--validate` reports which of these are missing.

## Keep my watchlists in step both ways

Titles added on the Plex watchlist show up on Simkl plan-to-watch, and the other way round.

```json settings
{
  "watchlists": true,
  "watchlists_direction": "both"
}
```

## Only send my Plex history and ratings to Simkl

Nothing from Simkl is written into Plex history or ratings.

```json settings
{
  "watched": true,
  "history_direction": "plex_to_service",
  "ratings": true,
  "ratings_direction": "plex_to_service"
}
```

## Only bring Simkl into Plex

Plex history and ratings are never sent to Simkl.

```json settings
{
  "history_direction": "service_to_plex",
  "ratings_direction": "service_to_plex"
}
```

## Sync every 6 hours

```json settings
{
  "minutes": 360
}
```

## Sync right after something is played in Plex

Turns on the `/webhook` endpoint. Add `http://your-host:5030/webhook?token=YOUR_SECRET` as a webhook in Plex. The token is optional but keeps others from triggering syncs.

```json settings
{
  "live_sync": true
}
```

```env
SIMKLARR_WEBHOOK_TOKEN=replace-with-a-long-random-string
```

## Put it behind an HTTPS reverse proxy

One proxy in front, served over HTTPS, reachable only under one name.

```env
SIMKLARR_TRUSTED_PROXY_COUNT=1
SIMKLARR_SECURE_COOKIES=true
SIMKLARR_ALLOWED_HOSTS=simklarr.example.com
FLASK_SECRET_KEY=replace-with-a-long-random-string
```

## Connect to Plex with environment variables

Use this when you do not want to sign in through the web UI. The base URL gets `http://` when it has no scheme.

```env
PLEX_BASEURL=http://192.168.1.10:32400
PLEX_TOKEN=replace-with-your-plex-token
PLEX_VERIFY_SSL=false
```

## Use a Simkl AUTH V2 app

New Simkl connections use AUTH V2 when these are set. Then connect Simkl in the web UI.

```env
SIMKL_V2_CLIENT_ID=replace-with-your-client-id
SIMKL_V2_CLIENT_SECRET=replace-with-your-client-secret
```

## Use an existing Simkl AUTH V1 app

```env
SIMKL_CLIENT_ID=replace-with-your-client-id
SIMKL_CLIENT_SECRET=replace-with-your-client-secret
```

## See more detail in the logs

```env
SIMKLARR_LOG_LEVEL=DEBUG
```

## Store config and state somewhere else

Both must be mounted volumes. The old `PLEXYTRACK_*` names still work, and the `SIMKLARR_*` name wins when both are set.

```env
SIMKLARR_CONFIG_DIR=/data/config
SIMKLARR_STATE_DIR=/data/state
```

## Check a setup without syncing

```
python -m simklarr --validate --json
python -m simklarr --dry-run --report-json -
```

`--validate` checks the files, the credentials, the token state and the Plex and Simkl connections. `--dry-run` lists what one sync would add on each side, with a reason for each item, and the watchlist removals too when removal sync is on. Neither syncs or refreshes a token. `--validate` writes no file. `--dry-run` writes only the file named by `--report-json PATH`, the only file it writes, and nothing when the report goes to stdout (`--report-json -`).
