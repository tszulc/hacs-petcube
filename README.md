# Petcube for Home Assistant

An independent custom integration for Petcube cameras. The first target is the
Bites 2 Lite. This project is unaffiliated with Petcube.

**Development build.** Setup creates one empty Home Assistant entry for
testing. The integration makes no network requests, stores no credentials,
and adds no devices or entities. Account sign-in and device discovery are the
next steps. Treat delivery and live video are still unimplemented.

## Try it in a development instance

1. Copy `custom_components/petcube` into the instance's
   `config/custom_components/` directory. Avoid overwriting another integration
   that uses the same `petcube` domain.
2. Restart Home Assistant and open **Settings → Devices & services → Add integration**.
3. Search for **Petcube** and confirm the development prompt.
4. Reload the entry, then remove it when finished. Remove it before testing
   a future build that requires sign-in.

The repository follows the HACS custom integration layout. Once published,
add its GitHub URL to HACS as a custom repository of type **Integration**.
The manifest currently assumes `tszulc/hacs-petcube`.

## Local checks

Use Python 3.14 and [uv](https://docs.astral.sh/uv/).

```sh
uv venv --python 3.14
uv pip install --group dev
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/python -m pytest -q
```

The test runs in a disposable Home Assistant instance. No camera or Petcube
account is required. GitHub Actions also runs hassfest and HACS validation.
The HACS brands check is skipped until artwork is available.

Keep account credentials, tokens, camera identifiers, network captures and
APK files out of the repository. Avoid automatic retries of physical commands
such as treat dispensing after ambiguous timeouts.

## Acknowledgments

[lyntoo/petcube-ha](https://github.com/lyntoo/petcube-ha) provided useful
background on Petcube integration with Home Assistant. This implementation
was written independently.
