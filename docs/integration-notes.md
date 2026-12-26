# Petcube integration notes

Last reviewed 2026-12-26. Use this as a starting point for the next change.
The API is unofficial. Keep account data, tokens, device IDs, APKs, raw logs
and network captures out of this repository.

## What works

| Evidence | Result | Limit |
| --- | --- | --- |
| Home Assistant running `aa17568` | One account loaded and one camera registered with zero entities | The entry loaded before the profile fallback and error changes. The original login failure was never isolated. |
| Owner identification and HA registry | A Bites 2 Lite appeared as `Petcube Bites 3` with firmware `4.3.4.3033` | One observation. Preserve the API model and check capabilities before offering physical controls. |
| Android 8.10.0 with no active Care plan | The owner confirmed live view, two-way audio and treat dispensing in the app | These are app capabilities. HA currently exposes device metadata only. |
| Offline HA tests | Simulated login, refresh, registry setup, reload, duplicate accounts and reauthentication | No live test of token expiry, profile fallback, or command delivery. |

## Account and device discovery

`custom_components/petcube/api.py` handles JSON requests under
`https://api.petcube.com/api/v1/`. The Android app and
[earlier community work](https://github.com/lyntoo/petcube-ha/pull/2)
informed the request format. Treat it as an observed interface.

1. The config flow exchanges an email and Petcube password at `POST login`.
   The client sends the app version and platform. It expects `access_token`
   and `refresh_token`. A legacy `token` alone is insufficient.
2. Use the login response's `user.id` when present. If it is missing, request
   `GET user/profile` with the access token. The Android login model does
   not declare a nested user, and its private API exposes a separate profile
   request. The fallback is covered by simulated responses.
3. Check `GET users/{account_id}/petcubes`. On an empty list or HTTP 404,
   try `GET petcubes`. Stop on authorization errors. Require at least one
   camera at initial setup. Use the account ID as the entry's unique ID.
4. HA stores the refresh token in entry data. Setup and reload exchange it
   at `POST token/refresh` and repeat discovery. Persist a rotated refresh
   token before fetching devices. Never automatically retry a password.
5. Register devices by stable camera ID. Discovery runs at setup and reload.
   There is no background polling or live media process. A missing camera
   on a later reload does not automatically delete its registry entry.

Google sign-in uses a separate Android flow. A saved password or a successful
Google login does not establish that Petcube password sign-in works. Password
reset did not resolve the observed case. The exact recovery steps are unknown.
For a future failure, collect the **step and status only**. A 400, 401 or 403
at password sign-in and a rejected session during profile or camera lookup
require different investigation.

## Next milestone: treat controls

The Android client declares `PrivateApi.makeThrowLaunch` as
`POST deviceActivity/treats/launch/{id}`. The community client sends a
numeric `strength`. Values 33, 66 and 99 are candidates from that project's
[authentication and strength update](https://github.com/lyntoo/petcube-ha/pull/2).
They have not been confirmed on this Lite. Android also has a native
`BitesLaunch` path. Whether the REST request works outside a video session
on this model is still open.

- First confirm the device's capabilities and units. Do not map every
  `Petcube Bites 3` to the Lite based on this single observation.
- Keep an authenticated client in the entry's runtime data for future
  actions. Serialize token renewal and preserve rotated tokens. Use a
  per-device strength selector and an explicit dispense button. Changing
  strength, setup and reload should never actuate the dispenser.
- Mock success, expired sessions, ambiguous timeouts and concurrent presses.
  Never replay a launch automatically after a timeout. A timeout may mean
  the command already reached the motor.
- Only test a real dispense with the owner present and explicit approval.
  Verify one press gives one launch at the lowest confirmed strength.

## Separate investigation: live media

Android 8.10.0 checks `SDPSession.isNgStreamingEnabled` first, then
`isEnetStreamingEnabled`, with PJSIP as the fallback. The observed live
session produced repeated `NgPlayer` video-frame log tags. This establishes
the player for that session only.

Static review of the Android arm64 libraries found the following paths.

| Component | Observation |
| --- | --- |
| `libplayerPetcube.so` | `NgPlayer::CallStart` starts a call and registers a media callback. `NgPlayer::play` creates the H.264 depacketizer, decoder and `StreamingLib`. |
| `libpet.so` | Call setup references SDP negotiation. The NG media path references UDP, endpoint selection and RTP-named functions. |

The camera uploaded about 0.79 Mbit/s during one live-view test. Router
upload and download increased by roughly 0.94 and 0.77 Mbit/s. A relay is
plausible. Whole-router counters and a wireless graph cannot identify the
destination. No standalone RTSP URL, directly playable RTP stream or
cloud-independent mode was established.

For future work, verify the media destination separately from signaling,
look for a supported stream export, and demonstrate independent playback
before choosing a bridge. Prefer forwarding compatible H.264 without
transcoding on resource-constrained HA hosts. Two-way audio is separate.
