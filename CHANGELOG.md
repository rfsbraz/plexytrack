# Changelog

## [0.6.2](https://github.com/rfsbraz/simklarr/compare/v0.6.1...v0.6.2) (2026-12-17)


### Features

* **cli:** add python -m simklarr --dry-run preview ([#35](https://github.com/rfsbraz/simklarr/issues/35)) ([4b29cdc](https://github.com/rfsbraz/simklarr/commit/4b29cdcc1bd4fc4302afbbac4b9ccf0706c58bd7))
* **cli:** add python -m simklarr --validate ([#34](https://github.com/rfsbraz/simklarr/issues/34)) ([32d8c0e](https://github.com/rfsbraz/simklarr/commit/32d8c0ea5876a7d18e17b9b04c11964339fcbac9))
* **config:** add JSON Schemas for settings.json and env vars ([#33](https://github.com/rfsbraz/simklarr/issues/33)) ([bad4f0e](https://github.com/rfsbraz/simklarr/commit/bad4f0e252f4e40734eed19cd67420d16af42ddf))
* **watchlist:** pass removals between Plex and Simkl ([#25](https://github.com/rfsbraz/simklarr/issues/25)) ([a5fe0c2](https://github.com/rfsbraz/simklarr/commit/a5fe0c2f68c3a7d562d55e5fc4188190cb0682ce))

## [0.6.1](https://github.com/rfsbraz/simklarr/compare/v0.6.0...v0.6.1) (2026-12-15)


### Features

* **ratings:** choose which side wins when ratings differ ([dc2a215](https://github.com/rfsbraz/simklarr/commit/dc2a215f38af96c065a8c749aab7a66f18c44b0e))
* **ratings:** choose which side wins when ratings differ ([f64db62](https://github.com/rfsbraz/simklarr/commit/f64db62727cd2369b5f14c3fddaaacd4243e7699))


### Bug Fixes

* **ratings:** match conflicts on every id and keep the import after a failed push ([cab6b22](https://github.com/rfsbraz/simklarr/commit/cab6b224491e1dcc0db12c2a64e3247c148f546b))
* **ratings:** warn on an invalid conflict winner and say Plex edits are reverted under Simkl wins ([8982144](https://github.com/rfsbraz/simklarr/commit/8982144c2f4a9666e57562759f2f88a1067bfacc))
* **simkl:** import ratings on the first run, match by type, fetch per type ([0b6eabd](https://github.com/rfsbraz/simklarr/commit/0b6eabdc98bdbc59c0b250f0a3f6686deb24b302))
* **simkl:** keep the ratings import pending when Plex cannot be read or rated ([f6f08cc](https://github.com/rfsbraz/simklarr/commit/f6f08ccb11670a96d886097dfc22d0e79b65e29b))
* **simkl:** read user_rating and anime rows when importing ratings ([f1565eb](https://github.com/rfsbraz/simklarr/commit/f1565eb59c66ae193e9d088ec8353fdcfc6bef45))
* **simkl:** read user_rating and anime rows when importing ratings ([b764a0d](https://github.com/rfsbraz/simklarr/commit/b764a0d1215ea9a4d5340841439cadfdb6ee75df))

## [0.6.0](https://github.com/rfsbraz/simklarr/compare/v0.5.7...v0.6.0) (2026-12-15)


### ⚠ BREAKING CHANGES

* **sync:** Trakt support is removed. The TRAKT_CLIENT_ID, TRAKT_CLIENT_SECRET and TRAKT_REDIRECT_URI variables are no longer read, and the trakt and both provider choices no longer exist. Use v0.5.7 if you need Trakt.

### Features

* **brand:** finish the Simklarr rename ([f3dc8d5](https://github.com/rfsbraz/simklarr/commit/f3dc8d55485faa2118d6ac605b181d73765bbbe4))
* **brand:** rename to Simklarr ([a01fc1c](https://github.com/rfsbraz/simklarr/commit/a01fc1c7a5083f1220d1583538ee21190456c673))
* **brand:** rename to Simklarr ([cb41830](https://github.com/rfsbraz/simklarr/commit/cb4183024312d8f7ff32f9eb7bac79bcaf0cc535))
* **simkl:** add AUTH V2 sign-in with PKCE and token refresh ([4b3202d](https://github.com/rfsbraz/simklarr/commit/4b3202db79d8ef17ac09cbbaaeeaf8e4f1f7716d))
* **simkl:** add AUTH V2 sign-in with PKCE and token refresh ([4f0b302](https://github.com/rfsbraz/simklarr/commit/4f0b3022702d66e464b17fa7c3f03a9684959f2f))
* **sync:** remove Trakt support ([b438fa9](https://github.com/rfsbraz/simklarr/commit/b438fa93bd56c65d33e3819725036609005151a5))


### Bug Fixes

* **auth:** keep a trailing question mark in the restored query ([2b17ce1](https://github.com/rfsbraz/simklarr/commit/2b17ce11b01ea4da4c9fa5ff7bd7d16468031dfd))
* **auth:** keep next on login redirect and let OAuth callbacks through ([6008e97](https://github.com/rfsbraz/simklarr/commit/6008e971bc33685f2fa3b81bcf771ac77ca3ae7b))
* **auth:** keep next on login redirect and let OAuth callbacks through ([c203260](https://github.com/rfsbraz/simklarr/commit/c20326057c17a599d4f596d0ee95060588c6dcc1))
* **auth:** require a single-use state on OAuth callbacks ([121425c](https://github.com/rfsbraz/simklarr/commit/121425c68b37794fefae9cda25a185e6fe764393))
* **brand:** point the README issues link at rfsbraz/simklarr ([ff38f74](https://github.com/rfsbraz/simklarr/commit/ff38f74919889829aadb0c2f698ac12ca97f7a94))
* **simkl:** do not move tracked titles back to plan-to-watch ([02f11a1](https://github.com/rfsbraz/simklarr/commit/02f11a1b72a0c2cdcd1224dfc08ae3558172f6d0))
* **simkl:** do not move tracked titles back to plan-to-watch ([c52f8fd](https://github.com/rfsbraz/simklarr/commit/c52f8fdcd6dbe5348036946eca65e2611887c990)), closes [#5](https://github.com/rfsbraz/simklarr/issues/5)
* **simkl:** match watchlist titles on any shared id and add to Plex one by one ([fe95166](https://github.com/rfsbraz/simklarr/commit/fe95166c18754c82d9a7ffb4d05670f20a62ddb4)), closes [#2](https://github.com/rfsbraz/simklarr/issues/2)
* **simkl:** reject non-ASCII OAuth state and warn on the Config page ([a9d63ee](https://github.com/rfsbraz/simklarr/commit/a9d63ee3d00a7a06d8e7fa27ad64aa1c9ae53ab1))
* **simkl:** request episodes for completed shows in the history read ([8fa2960](https://github.com/rfsbraz/simklarr/commit/8fa2960243528ac751b80b174a92a2a018b8fad2))
* **simkl:** scope watchlist id matches by media type and stop on 429 ([98a5a91](https://github.com/rfsbraz/simklarr/commit/98a5a91f96aa6a00d6c1ae15739916c3a971a462))
* **simkl:** stop reading GET /sync/history, which is now POST-only ([fc8f57f](https://github.com/rfsbraz/simklarr/commit/fc8f57f635ba22d68604744396dbe66bb549bcc0))
* **simkl:** stop reading GET /sync/history, which is now POST-only ([b73db5c](https://github.com/rfsbraz/simklarr/commit/b73db5ce7e7537c81448f4ad9b6464032538b718)), closes [#10](https://github.com/rfsbraz/simklarr/issues/10)
* **simkl:** stop watchlist sync ending in error on titles already on Plex ([4833f3e](https://github.com/rfsbraz/simklarr/commit/4833f3e8f7617cfdaf24ed4f2046cdc7fea51209))
* **simkl:** treat anime movies as movies when matching tracked titles ([d9f1ad3](https://github.com/rfsbraz/simklarr/commit/d9f1ad34cbf4a428ea6afc213a218a81501bfa9f))
* **utils:** ignore bare or non-numeric ids in guid_to_ids ([42641cc](https://github.com/rfsbraz/simklarr/commit/42641ccf56d927137e4f370b642da649d383f803))

## v0.5.7 (2026-08-25)

### Strict Simkl matching

- **External-ID-only history import** (#255): Simkl movies and episodes are now applied to Plex only when their IMDb, TMDB, TVDB, or AniDB identifiers resolve to the expected media type. Unmatched items are skipped and logged instead of falling back to a potentially ambiguous title.
- **Exact episode parent resolution**: tuple-based Simkl episode keys now resolve the Plex show by GUID first, then select the episode by season and number. This prevents identically named series, such as the anime and live-action versions of *One Piece*, from sharing watched state.
- **Performance preserved**: strict episode matching extends the bulk index introduced in v0.5.6 with Plex parent rating keys, retaining one bulk episode load per TV library and one cached fallback load per exact show.

### Tests

- Added regression coverage for duplicate show titles, unknown show and movie GUIDs, bulk exact-parent matching, and the cached strict fallback path.

## v0.5.6 (2026-08-22)

### Plex watched-history performance

- **Bulk episode resolution** (#253): service-to-Plex imports now fetch and index each TV library's episodes once instead of repeating section, show, and episode lookups for every watched episode.
- **Fast fallback matching**: episodes are indexed by external GUID and by normalized show/season/episode position. If a bulk query is unavailable, PlexyTrack caches one episode listing per show instead of querying the show for every item.
- **Correct watched-state checks**: PlexAPI's `isWatched` property is no longer called as a function, eliminating unnecessary title searches for movies that were already found by GUID.
- **Visible progress**: large Plex watched-state updates now log progress every 100 processed items instead of appearing stuck after the GUID-index message.

### Tests

- Added regression coverage for bulk episode indexing, tuple-based Simkl episode keys, the cached compatibility fallback, and PlexAPI watched-state properties.
- Verified the fix with both the minimum supported PlexAPI 4.15.0 and the current PlexAPI 4.18.2.

## v0.5.5 (2026-08-09)

### Simkl collection sync

- **Plex collection import for Simkl** (#248): the Collection checkbox is now available when Simkl is selected. PlexyTrack adds movies and shows that are present in the Plex library but not yet tracked by Simkl to **Plan to Watch**.
- **Status-safe reconciliation**: titles already present anywhere in the Simkl library are skipped, so `watching`, `completed`, `hold`, and `dropped` statuses are never moved back to Plan to Watch.
- **Honest provider controls**: Simkl collection sync is shown as Plex → Simkl only. Liked Lists remains disabled because Simkl's public API does not yet expose named Custom Lists.

### Documentation

- Clarified the different collection/list capabilities provided by Trakt and Simkl in the README and Unraid template.

### Tests

- Added regression coverage for missing-title imports, status preservation, batching, unresolved Simkl matches, no-op runs, and the enabled Simkl UI control.

## v0.5.4 (2026-07-21)

### Watchlist sync

- **Simkl watchlist-only sync** (#246): the standalone watchlist-only run (the "sync watchlist" job, `trigger=once, mode=watchlist`) no longer bails out with *"Watchlist sync is only supported with Trakt provider."* when Simkl is the selected tracker. The Plex Discover ↔ Simkl plan-to-watch bidirectional sync (already used inside the full sync) is now reachable from the watchlist-only path as well. In **Both** mode the standalone run drives Trakt and Simkl in the same pass. The full-sync Trakt path is unchanged.

## v0.5.3 (2026-07-09)

### Login page

- **Fix invisible logo**: the app logo (`logo.png`) is a white glyph on a transparent background, so it disappeared against the white login card. The `.login-logo` badge now paints the brand accent colour behind it, so the logo renders as a proper blue badge in both light and dark themes.

## v0.5.2 (2026-07-09)

### Logs page

- **Reliable live refresh**: the Logs viewer now polls with cache-busting and the `/api/logs` (and `/api/sync_status`) responses send `no-store` / `X-Accel-Buffering: no` headers, so browser and reverse-proxy caching can no longer freeze the stream. A once-per-second heartbeat shows the line count and "updated Ns ago" so liveness is visible even during quiet periods.
- **Clearer formatting**: log rows now use aligned, colour-coded level badges, zebra striping, row hover and proper message wrapping instead of a cramped single line.

### Sync status accuracy

- A run that aborts early without raising (e.g. a failed Plex connection test, which the pipeline logs instead of raising) is now reported as **error** on the Sync page instead of a misleading *success*.

## v0.5.1 (2026-07-09)

### Observability

- **Live sync status** on the Sync page: shows whether a periodic sync is scheduled, the interval, and when the next run fires (absolute time + countdown). One-off ("Sync Once"), scheduled and webhook-triggered runs now report when they started, when they finished and the outcome (success / error / stopped), with a live status badge.
- **New Logs page**: a read-only, real-time viewer of the application log stream in the sidebar. Logs are colour-coded by level, filterable (Debug/Info/Warning/Error), pausable, and auto-scroll. Backed by an in-memory ring buffer (size configurable via `PLEXYTRACK_LOG_BUFFER`, default 2000 lines) exposed through `/api/logs`; the sync state is exposed through `/api/sync_status`.

## v0.5.0 (2026-07-09)

### New sync connections (Plex ↔ Trakt ↔ Simkl)

- **Delta sync**: uses Trakt `/sync/last_activities` and Simkl `/sync/activities` to skip service → Plex pulls whose category hasn't changed since the last run (fails open, so it never syncs less than before).
- **Dual-provider mode ("Both")**: run the full sync against Trakt **and** Simkl in a single pass, freezing one Plex window across providers.
- **Direct Trakt ↔ Simkl bridge**: mirror ratings, watchlist and movie history straight between the two services.
- **Playback progress ("continue watching")**: mirror in-progress resume points between Plex, Trakt and Simkl (Trakt `/sync/playback` + scrobble, Simkl scrobble + `/sync/playback`).
- **Plex Discover watchlist hub**: bidirectional Plex Discover watchlist ↔ Simkl plan-to-watch, alongside the existing Trakt watchlist sync.
- **Discovery collections**: Trakt recommendations/trending/popular/anticipated and Simkl trending (public CDN) materialized as dynamic Plex collections.
- **Cross-service anime matching** via Simkl's MAL/AniDB id graph; Trakt collection now carries technical metadata and supports shows/episodes.

### Security (public exposure hardening)

- **Security response headers**: Content-Security-Policy, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`, and HSTS on HTTPS. The `Server` header no longer leaks the Werkzeug version.
- **Request-size limit** (`PLEXYTRACK_MAX_UPLOAD_MB`, default 32) so oversized uploads (e.g. `/backup/restore`) are rejected with 413.
- **Optional Host allowlist** (`PLEXYTRACK_ALLOWED_HOSTS`) to block Host-header spoofing.
- **Production WSGI server**: the container now runs under **waitress** instead of the Werkzeug dev server (`wsgi.py`).
- **Startup security self-check** that warns about weak exposure configuration.

### Logging & housekeeping

- **Improved logging**: module name in the log format and a configurable level via `PLEXYTRACK_LOG_LEVEL`.
- Translated all remaining Spanish code comments to English.
- Documented the default `admin/admin` login and the internet-exposure checklist in the README.

### Tests

- Added test suites for delta sync/Group B, dual provider, the bridge, playback, the watchlist hub, discovery collections and anime matching, plus new security tests. 224 tests passing.

## v0.4.12 (2026-07-09)

### Security

- **CSRF protection**: State-changing requests now require a per-session CSRF token (synchronizer token distributed via a readable cookie, attached automatically to fetch requests and form submissions). The `/login` and Plex `/webhook` endpoints are exempt.
- **Proxy-aware login rate limiting**: `X-Forwarded-For` is only trusted when `PLEXYTRACK_TRUSTED_PROXY_COUNT` > 0, so a directly-exposed instance can no longer be tricked into accepting a spoofed client IP that bypasses the 5-attempts / 5-minutes brute-force limiter. A successful login now clears the counter.
- **Secure cookies**: Session and CSRF cookies can be marked `Secure` via `PLEXYTRACK_SECURE_COOKIES=true` for HTTPS deployments.
- **Reinforced password policy**: The minimum password length is now 8 (configurable via `PLEXYTRACK_MIN_PASSWORD_LENGTH`), with an upper bound to avoid hashing-based denial of service.
- **Default-credential handling**: Signing in with the shipped `admin/admin` login now forces a password change before the app can be used. Existing custom passwords that fall short of the new policy show a dismissible notice offering to change or ignore.
- **Optional webhook secret**: Setting `PLEXYTRACK_WEBHOOK_TOKEN` requires the `/webhook` endpoint to be called with a matching `?token=` (or `X-Webhook-Token` header).

### Tests

- **Added `tests/test_security.py`**: 21 tests covering rate limiting, CSRF enforcement, cookie flags, password policy, the forced/soft password-upgrade flows and the webhook token.

## v0.4.11 (2026-07-07)

### Bug Fixes

- **Fixed Docker Compose startup with missing directory variables**: Compose now falls back to `/config` and `/state` when `PLEXYTRACK_CONFIG_DIR` or `PLEXYTRACK_STATE_DIR` are not set.
- **Hardened startup against empty directory variables**: Empty `PLEXYTRACK_CONFIG_DIR` and `PLEXYTRACK_STATE_DIR` values now fall back to the container defaults instead of crashing on `os.makedirs("")`.

### Documentation

- **Updated Docker Compose directory setup**: The README now documents `PLEXYTRACK_CONFIG_DIR` and `PLEXYTRACK_STATE_DIR` instead of the unused `PLEXYTRACK_DATA_DIR`.

## v0.4.10 (2026-04-20)

### Bug Fixes

- **Fixed incremental Plex history sync in non-UTC timezones**: Naive `viewedAt` datetimes returned by PlexAPI were being stamped as UTC instead of converted from the container's local timezone. This shifted recent watches backwards by the local UTC offset and caused incremental history syncs to return 0 new items after the initial full sync.

### Tests

- **Added regression coverage for naive Plex timestamps**: Added a test that verifies naive local datetimes are converted to the correct UTC timestamp before incremental sync comparisons.

## v0.4.9 (2026-04-05)

### Bug Fixes

- **Fixed Plan to Watch movies being marked as watched in Plex**: The Simkl `/sync/all-items` endpoint returns items from all list statuses (plantowatch, watching, completed, hold, dropped). The sync logic was treating every returned item as watched without checking the status field, causing Plan to Watch, On Hold, and Dropped movies and shows to be incorrectly marked as watched in Plex. Now only items with status `completed` or `watching` are included in the watched history.
- **Fixed incorrect Simkl API field name for list status**: The Simkl API returns the watchlist status in a field called `status` (not `list` as suggested by some API docs). The filter now checks `status` with `list` as a fallback for robustness.
- **Synchronized version strings**: All `APP_VERSION` constants across `app.py`, `simkl_utils.py`, and `trakt_utils.py` are now consistent.

### Maintenance

- **Synced .gitignore and .dockerignore**: Added missing `*.db`, `*.sqlite3`, and `Backup/` entries to `.gitignore`. Removed duplicate `.env` entry from `.dockerignore`.
- **Added comprehensive test suite for plan-to-watch filtering**: 41 tests covering all list statuses, ID types (IMDB, TMDB, TVDB, anidb), full seasons, anime, mixed responses, edge cases, and field name fallback.

## v0.4.8 (2026-02-24)

### New Features


### Bug Fixes

- **Fixed incremental Plex history scan failing silently**: The `mindate` parameter passed to PlexAPI's `history()` was a string instead of a `datetime` object, causing `'str' object has no attribute 'timestamp'` errors that were silently caught. All 5 `history()` calls in `plex_utils.py` now properly convert the string to a `datetime` before use.
- **Fixed watched status not detected for `markPlayed()` items**: Items marked as watched via `markPlayed()` update `lastViewedAt` but not `updatedAt`. The history fallback logic now uses `lastViewedAt` as the primary fallback timestamp instead of `updatedAt`.
- **Removed 748 lines of triplicate function definitions**: Three duplicate definitions each of `get_trakt_history_basic`, `update_trakt`, and `update_simkl` (plus one extra standalone `update_simkl`) were removed from `app.py`. The app now correctly uses the imported versions from `trakt_utils.py` and `simkl_utils.py`.
- **Fixed safety check blocking incremental bidirectional sync**: The safety condition that prevents syncing when no items are found now only applies to full syncs, not incremental ones where returning few items is expected behavior.
- **Fixed Trakt items missed due to minute-level timestamp truncation**: Trakt truncates `watched_at` to the nearest minute. A 2-minute safety margin is now applied to the `start_at` filter when fetching incremental Trakt history, preventing recently added items from being skipped.
- **Fixed show title substring matching returning wrong show**: `get_show_from_library()` used Plex's `sec.get(title)` which does substring matching — searching for "Evil" returned "Ash vs. Evil Dead". Now prefers exact title matches and falls back to search with exact-match preference. This affected both Trakt and Simkl sync.
- **Removed 232 lines of duplicate Simkl functions from `app.py`**: `simkl_request`, `simkl_search_ids`, `simkl_movie_key`, and `get_simkl_history` were all redefined locally in `app.py`, overriding imports from `simkl_utils.py`. The enhanced `get_simkl_history` (with `/sync/all-items` augmentation for completed movies and episodes) was moved to `simkl_utils.py` and the duplicates removed.
- **Fixed Simkl episode sync re-sending episodes every cycle**: Plex episode keys are episode-level GUIDs (e.g., `"imdb://tt10864014"`), while Simkl episode keys from `/sync/all-items` are show-level tuples (e.g., `("imdb://tt9055008", "S01E03")`). The set difference comparison never matched because strings ≠ tuples. Added a secondary lookup by `(show_title, episode_code)` to correctly detect already-synced episodes in both sync directions.
