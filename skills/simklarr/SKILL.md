---
name: simklarr
description: "Use when the user wants to set up, change, check or preview Simklarr, the Plex to Simkl sync: writes settings.json and env vars, runs validate, previews one sync, and asks before the first real sync. Not for Trakt or Plex server administration."
license: MIT
compatibility: "Shell access to the machine or container that runs Simklarr (docker exec or python -m simklarr from its folder)."
metadata:
  author: Rodrigo Braz
---

# Set up Simklarr

Simklarr syncs Plex watch history, ratings and watchlists with Simkl. It is configured in the web UI, with environment variables and with `settings.json`. This skill writes the last two, checks them, shows what one sync would do, and asks the user before anything real runs.

## Inputs

What the user wants in plain words; how Simklarr runs (container name, compose file or folder); whether the web UI steps are already done.

## Procedure

1. Find the install. For Docker, `docker ps` and the compose file give the container name and the environment. The config folder is the value of `SIMKLARR_CONFIG_DIR` (or the old `PLEXYTRACK_CONFIG_DIR`) in that environment, `/config` when neither is set. The settings file to edit is `settings.json` in the host folder mounted there.
2. Read `schema/settings.schema.json`, `schema/env.schema.json` and `docs/recipes.md` in the repository (or the same files on GitHub under rfsbraz/simklarr). Match the user's goal to a recipe. Ask only for what is missing, such as the Plex address.
3. Write the changes. Copy `settings.json` to `settings.json.bak` first, then merge: keep every key the user already has and change only what the goal needs. Put env vars in the compose file or `.env`.
4. Do not ask the user to paste a token or password into the chat, and never print one. Secrets go into the env file or the web UI. Check their presence with `--validate`, which never prints them.
5. Do not restart or recreate the running container yet. When the app starts with a Plex user selected it resumes its schedule, and a sync could run before the user agrees. Run the checks in a one-off container made from the updated compose file, which reads the same volumes and the new environment and starts no schedule: `docker compose run --rm --no-deps --entrypoint python simklarr -m simklarr --validate --json`. Without compose, `docker run --rm` the same image with the same `-v` and `--env-file` options and `--entrypoint python`.
6. Run `--validate --json` that way. Each check has a field path such as `settings.minutes` or `env.SIMKLARR_HSTS_MAX_AGE`. Fix errors and repeat until `ok` is true. Warnings are worth reading but do not fail. Four things only the user can do in the web UI: sign in to Plex, connect Simkl, choose Simkl on the Config page, and pick the Plex user. Tell the user which are missing and wait.
7. Run `--dry-run --report-json -` the same way. It reads both services and lists what one sync would add on each side for history, ratings and the watchlist, with a reason for each item. Exit code 1 or a `blocked` value means it could not preview; fix that first.
8. Summarize the preview in plain words: counts per section and direction, a few example titles, anything large or surprising, the `notes`, and what is not previewed (the `not_previewed` list). Say what will change on Plex and what on Simkl.
9. Ask the user for an explicit yes before the first real sync. This skill does not run a sync. After the yes, apply the config by recreating the service (`docker compose up -d`), then tell the user to press Sync once in the web UI, or leave the schedule to run.
10. After the first sync, run `--validate` again and report the result.

## Output contract

The settings and env changes made, the validate result, the preview summary, and a clear statement that no sync has run until the user says yes.

## Quality gates and failure handling

Never claim a check passed without running it. Never restart or recreate the service before the user's yes. Never edit `auth.json`, `credentials.json`, `selected_user.json` or `provider.json` by hand; the web UI owns them. If `--validate` reports a connection error, report it as is and stop; do not retry with other credentials. Do not run a real sync, press the UI sync button, or call `/sync_once` yourself. If a command is missing, the install is older than the validate and preview commands: tell the user to update.

## Tools and dependencies

A shell in or next to the Simklarr container, and a way to read and write the config folder. The commands use only the Python standard library plus what Simklarr already needs.

## Example

"Keep my watchlists in step both ways." Use the first recipe: set `watchlists` to true and `watchlists_direction` to `both`, restart, validate, preview. The preview lists titles that would be added to Simkl and to Plex. Ask the user, then let them run the first sync.

## Bundled resources

- [Recipes](../../docs/recipes.md)
- [settings.json schema](../../schema/settings.schema.json)
- [Environment variable schema](../../schema/env.schema.json)
- [llms.txt](../../llms.txt)
