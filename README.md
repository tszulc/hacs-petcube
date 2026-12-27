# Petcube for Home Assistant

An independent custom integration for Petcube cameras. The first target is the
Bites 2 Lite. This project is unaffiliated with Petcube.

**Development build.** Sign in with a Petcube email and password to discover
cameras under **Settings → Devices & services → Petcube**. Each camera gets
a Home Assistant device with its name and, when available, model and firmware.
Bites cameras also expose a **Dispense treat** button and a **Throwing
strength** selector. Live video, event notifications and two-way audio
are still under investigation.

## Status, firmware and audio settings

The integration reads device details and settings at setup and every two
minutes. Reload the entry to discover new cameras.

| Entity | Meaning |
| --- | --- |
| Online | Petcube's explicit connectivity flag. Missing status is unknown. A failed detail request makes this entity unavailable. |
| Firmware | Installed software version reported by Petcube. It never installs updates. |
| Hear my pet | Camera audio setting for hearing your pet. |
| Let my pet hear me | Audio setting for the other direction. |
| Push-to-talk | Petcube's push-to-talk preference. |

Audio switches appear only for settings the service reports as boolean
values. Check microphone privacy before changing a shared camera. These
are camera preferences, not a microphone stream or a live talk button.
A change sends one field and reads the settings back. If the result is
uncertain, check the Petcube app before trying again. The integration
never automatically repeats a settings change.

These entities have been tested with simulated responses. Availability and
the effect of each preference still need verification on real devices.

## Treat controls

Controls appear for the Bites, Bites 2, Bites 2 Lite and Bites 3 model
names, with or without the Petcube prefix. The model reported by the API
determines eligibility. Other cameras remain visible in the device registry.

1. Choose **Low**, **Medium** or **High** for the camera. Low is the default.
   The selector remembers its last valid setting in Home Assistant. Changing
   it never launches a treat or changes the Petcube app's settings.
2. Press **Dispense treat** once to request a physical throw. The strength
   is captured when you press. The integration renews the session first,
   rejects overlapping presses for that dispenser and sends at most one
   launch request per press.
3. If confirmation fails, check the dispenser before pressing again. A
   timeout can occur after the motor has already run. Avoid automatic
   retries in automations.

The controls have been tested with simulated responses only. For the first
live test, supervise the dispenser, select Low, and verify a single press
before enabling any automation.

The integration uses an unofficial Petcube cloud API. One Bites 2 Lite
was discovered successfully and appeared as `Petcube Bites 3` in Home
Assistant. The integration does not use Petcube Care. See the
[integration notes](docs/integration-notes.md) for the testing evidence,
account flow, known limits and next steps for controls and live video.

## Install with HACS

Add `https://github.com/tszulc/hacs-petcube` to HACS as a custom repository
of type **Integration**. Download Petcube, restart Home Assistant, then
follow the sign-in instructions below. The integration bundles its own
community icon for Home Assistant 2026.3 and later.

## Manual installation and sign-in

1. Copy `custom_components/petcube` into the instance's
   `config/custom_components/` directory. Avoid overwriting another integration
   that uses the same `petcube` domain.
2. Restart Home Assistant and open **Settings → Devices & services → Add integration**.
3. Search for **Petcube** and enter your email and Petcube password in Home
   Assistant. Petcube may email you a sign-in notification. Google, Apple
   and magic-link sign-in are not implemented.
4. Check the device list. Reload the entry to repeat discovery after adding
   or renaming a camera. Devices missing from a subsequent response are
   retained to avoid deleting devices during temporary API failures.

An empty entry from the first development build will ask you to sign in.
Each account can have one entry. If the saved session expires, reauthenticate
with the original account. A service outage triggers a setup retry instead.

The integration sends your password to Petcube during sign-in. It saves the
account ID and refresh token in Home Assistant's config entry. Treat Home
Assistant storage and backups as sensitive. The password, email address and
short-lived access token are not saved in the entry. Never share tokens or
credentials in issues.

## Troubleshooting sign-in

If you use **Sign in with Google**, confirm the account email in the
Petcube app. The integration accepts a Petcube password only. Never enter
your Google password in Home Assistant. A successful Google sign-in does
not confirm that the account has a separate Petcube password.

If you need a Petcube password, try **Forgot password?** in the Petcube app
for that same address. If the app does not offer recovery for your account,
contact Petcube support before creating another account. Verify that email
and password sign-in opens the account that owns your cameras.

If that works in the app but setup still fails, report the step and status
shown by Home Assistant. Do not post account identifiers, credentials,
tokens or raw API responses.

## Local checks

Use Python 3.14 and [uv](https://docs.astral.sh/uv/).

```sh
uv venv --python 3.14
uv pip install --group dev
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/python -m coverage run -m pytest -q
.venv/bin/python -m coverage report
```

CI requires 100% statement and branch coverage of the integration.
Tests run in a disposable Home Assistant instance. No camera or Petcube
account is required. GitHub Actions also runs hassfest and HACS validation.
The HACS action runs all integration checks, including the local brand icon.

Keep account credentials, tokens, camera identifiers, network captures and
APK files out of the repository. Avoid automatic retries of physical commands
such as treat dispensing after ambiguous timeouts.

## Releases

[Release Please](https://github.com/googleapis/release-please-action) runs
on pushes to `main` and can be dispatched manually on that branch. In the
GitHub repository's **Settings → Actions → General → Workflow permissions**,
enable **Allow GitHub Actions to create and approve pull requests**. The
workflow uses the built-in token and does not approve or merge its own PRs.

Keep [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/)
on `main`. If squash-merging a PR with a bracketed title, edit the squash
commit subject to preserve its type, for example `fix: handle expired sessions`.

1. The first release PR proposes `0.1.0` from the existing history. Subsequent
   fixes bump the patch version and features bump the minor version. Mark
   breaking changes with `!` or a `BREAKING CHANGE:` footer. Before 1.0, they
   bump the minor version.
2. Review the generated [changelog](CHANGELOG.md), `version.txt`, the version
   in `custom_components/petcube/manifest.json`, and the release manifest
   together. If GitHub does not start **Validate** automatically for the bot's
   PR, dispatch **Validate** on the release branch before merging.
3. Merge the release PR with its generated title and labels intact. The next
   run tags the merge on `main` (for example `v0.1.0`) and publishes a GitHub
   release with the changelog notes. No manual tag is needed.

## Before applying for HACS default inclusion

Keep custom installation available while testing real cameras. Verify sign-in,
discovery and reload on a real account before advertising device support.

1. Verify the repository description, topics, issue tracker and recognized
   open-source license. Check that the integration domain does not conflict
   with Home Assistant Core.
2. Confirm that **Validate** passes on the release candidate, including
   Hassfest and HACS without ignored checks. Save the workflow links.
3. Publish a GitHub release after the checks pass. Record its URL.
4. Follow the [HACS inclusion guide](https://www.hacs.xyz/docs/publish/include/)
   and [submission checklist](https://github.com/hacs/default/blob/master/.github/PULL_REQUEST_TEMPLATE.md)
   when proposing the repository for the default list.

## Acknowledgments

[lyntoo/petcube-ha](https://github.com/lyntoo/petcube-ha) provided useful
background on Petcube integration with Home Assistant. This implementation
was written independently.
