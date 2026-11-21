# Instagram OAuth setup and live publishing validation

Status: Parked at the user's request on 2026-11-19. The user confirmed the Instagram account was disabled. The failed demo is saved for eventual retry with an eligible connection.

## Goal and accepted constraints
Connect a real professional Instagram account through SupoClip Settings → Socials, then publish a demo Reel and measure Meta's media ingestion time. Use local containers and the public HTTPS tunnel; defer R2 and paid storage. Do not declare end-to-end completion before OAuth, publication, and permalink verification succeed.

## Evidence & Implementation (2026-11-18)
- User configured Facebook Login for Business / Unified Login configuration on Meta for Developers:
  - `INSTAGRAM_APP_ID`, `INSTAGRAM_APP_SECRET`, `INSTAGRAM_CONFIG_ID`, and `INSTAGRAM_OAUTH_URI` configured in `.env`.
  - `SOCIAL_PUBLISHING_PROVIDERS` updated to include `instagram`.
  - Redirect URI set to `${NEXT_PUBLIC_APP_URL}/api/social/callback/instagram`.
- Backend config updated:
  - In `backend/src/config.py`: Added `instagram_config_id` and `instagram_oauth_uri` (with `META_*` fallbacks).
- Instagram provider updated with Unified Login support (`backend/src/social/instagram.py`):
  - Added `is_unified_login` property checking for `instagram_config_id` or `instagram_oauth_uri`.
  - `build_authorize_url`: Dynamic query substitution supporting Meta's Dialog OAuth template (`facebook.com/dialog/oauth`) with `config_id`, `state`, and `redirect_uri`.
  - `exchange_code`: Exchanges code at `https://graph.facebook.com/v21.0/oauth/access_token` and upgrades to 60-day token via `grant_type=fb_exchange_token`.
  - `refresh_tokens`: Renews Meta user access token via `grant_type=fb_exchange_token`.
  - `fetch_profile`: Queries `GET /me/assigned_instagram_accounts` with fallback to `GET /me/accounts` (pages with `instagram_business_account`), extracting `ig_user_id`.
  - `publish` & `complete_publish`: Routes container creation and publish calls to `https://graph.facebook.com/v21.0/{ig_user_id}/media` and `media_publish`.
  - `redacted_errors` in `backend/src/social/base.py`: Redacts `fb_exchange_token` to ensure credentials never leak in logs or error traces.
- Automated tests:
  - Unit tests added in `backend/tests/unit/test_social_providers.py` for Unified Login authorize URL, token exchange, account discovery, and Reels publishing.
  - Full social test suite passed: 136/136 tests.

## Verification progress (2026-11-19)
- The backend and worker have matching Unified Login credentials and callback/media origins. The running backend generates a Meta Dialog URL with the configured ID and exact callback.
- The public HTTPS tunnel serves Settings → Socials. The signed-out connect route redirects to sign-in on the same origin. A callback without an authorization code returns to Socials with an error.
- The user confirmed the account connected. The database contains an active Unified Login account with an Instagram account ID. The prior Reel attempt created a container but Meta reported media processing error `2207077`.
- Reproduced a `HEAD` timeout on both the local frontend and the public tunnel. The frontend made a `GET` behind each `HEAD` and waited for the response stream to cancel. Added `HEAD` to the backend file route and forwarded the request directly. A generated demo MP4 now returns `200` for `HEAD` and full `GET` and `206` for ranged `GET` through the tunnel. Downloaded bytes matched the original.
- Accounts without an ID are skipped during assigned-account discovery, allowing discovery to fall back to a linked Facebook Page. Updated the env template, setup docs, and changelog.
- Backend social and cron unit tests passed (139 tests). Frontend callback, media proxy, and changelog tests passed (14 tests). `make check` passed and the new entry rendered on local `/changelog`.

## Live demo attempt (2026-11-19)
- With user approval, generated a four-second blue test clip and queued it through the normal publishing service with the caption `SupoClip publishing test`.
- Meta rejected container creation with Graph error `100`, subcode `33`. No container ID, published media ID, or permalink was recorded.
- Meta introspection showed a valid system-user token with `instagram_content_publish`, but `/me/assigned_instagram_accounts` returned zero accounts. Profile and publishing-limit lookups for the saved account failed on Graph v21.0 and v27.0. The Page fallback also returned zero linked Instagram profiles.
- The reported reconnect did not update the stored connection. While checking the browser flow, Instagram displayed a disabled-account screen. The demo remains failed and can be retried when Meta assigns the original account to the connection.

## Next execution steps
1. Complete OAuth with an active professional account and verify that Meta returns the intended account from `/me/assigned_instagram_accounts` and allows a publishing-limit lookup.
2. Retry the existing demo post if the original account is restored. Verify container creation, polling, publication, and permalink generation. Confirm the destination before publishing to a different account.
3. Record ingestion timing and archive this plan after live verification succeeds.

## Sources
- https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/
- https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/get-started
- https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/authentication
- https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-instagram-login/business-login

## Completion gate
The local configuration and automated checks are verified. A Meta-assigned Instagram account and a live Reel permalink remain required. Preserve the existing working-tree edits.
