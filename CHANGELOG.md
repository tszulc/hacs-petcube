# Changelog

## [0.2.0](https://github.com/tszulc/hacs-petcube/compare/v0.1.0...v0.2.0) (2026-12-27)


### Features

* add dispense buttons and per-camera throwing strength for Petcube Bites ([ca362ca](https://github.com/tszulc/hacs-petcube/commit/ca362ca05314198832c234adc8f5688bb15a6015))
* expose camera connectivity, installed firmware and audio preferences ([9fe92d1](https://github.com/tszulc/hacs-petcube/commit/9fe92d132457cb7414828db5e0cf00327c1f00d1))
* read Petcube camera details and patch individual audio settings ([9fe92d1](https://github.com/tszulc/hacs-petcube/commit/9fe92d132457cb7414828db5e0cf00327c1f00d1))
* send a single Petcube treat launch at the selected strength ([ca362ca](https://github.com/tszulc/hacs-petcube/commit/ca362ca05314198832c234adc8f5688bb15a6015))


### Bug Fixes

* drain active treat requests before replacing dispenser locks on reload ([ca362ca](https://github.com/tszulc/hacs-petcube/commit/ca362ca05314198832c234adc8f5688bb15a6015))
* invalidate unconfirmed audio settings on cancellation ([9fe92d1](https://github.com/tszulc/hacs-petcube/commit/9fe92d132457cb7414828db5e0cf00327c1f00d1))
* preserve the camera polling deadline after audio writes and failed confirmations ([9fe92d1](https://github.com/tszulc/hacs-petcube/commit/9fe92d132457cb7414828db5e0cf00327c1f00d1))
* renew expired sessions on either camera read without losing valid details ([9fe92d1](https://github.com/tszulc/hacs-petcube/commit/9fe92d132457cb7414828db5e0cf00327c1f00d1))
* report connectivity only from the latest camera detail response ([9fe92d1](https://github.com/tszulc/hacs-petcube/commit/9fe92d132457cb7414828db5e0cf00327c1f00d1))
* restore audio switches when a failed write overlaps a poll ([9fe92d1](https://github.com/tszulc/hacs-petcube/commit/9fe92d132457cb7414828db5e0cf00327c1f00d1))
* skip queued Petcube polls once an entry begins unloading ([9fe92d1](https://github.com/tszulc/hacs-petcube/commit/9fe92d132457cb7414828db5e0cf00327c1f00d1))

## 0.1.0 (2026-12-26)


### Features

* add async Petcube authentication and camera discovery client ([e4a8971](https://github.com/tszulc/hacs-petcube/commit/e4a89717c2e433d098660f5acc831562cfd5234f))
* bundle a Petcube community icon and enable full HACS validation ([5d63875](https://github.com/tszulc/hacs-petcube/commit/5d63875b4ee06d63c2a0597f99419ffb294ac174))
* scaffold the Petcube Home Assistant integration ([b775939](https://github.com/tszulc/hacs-petcube/commit/b7759392e0987467b05438b92adb9178ef43fa33))
* sign in to Petcube and register discovered cameras in Home Assistant ([54f1f9c](https://github.com/tszulc/hacs-petcube/commit/54f1f9c196a327ae193137ae774f6d6b3798038c))


### Bug Fixes

* distinguish login refusals from camera access errors and clarify Google sign-in ([cbf9ffa](https://github.com/tszulc/hacs-petcube/commit/cbf9ffa68ac5470fab3739ee5d0a06ab02cfb065))
* retrieve the Petcube profile when login omits the account ID ([cbf9ffa](https://github.com/tszulc/hacs-petcube/commit/cbf9ffa68ac5470fab3739ee5d0a06ab02cfb065))

## Changelog
