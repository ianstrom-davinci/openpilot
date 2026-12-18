# 2022–24 MDX development — not for installation or driving

Directly based on [sunnypilot master a5e55a42](https://github.com/sunnypilot/sunnypilot/commit/a5e55a425449d09d4f977f56d9a513b75b7e183c), following the openpilot 1.0 merge. This is source, not a stable release or a prebuilt device image. `opendbc_repo` pins the companion vehicle library. No MVL dependency.

For `ACURA_MDX_4G`, the application selects passive mode and `noOutput` after parameter overrides. The vehicle library independently blocks controller output and Honda ECU initialization. The TJA encoder is tested only in memory. Startup timing is modelled separately, **not a live handoff fix**. Fingerprinting/firmware queries are distinct from controller output; this application is not a listen-only CAN tool.

## Reproduce the checks

With Git, Python and the upstream vehicle-library test dependencies installed, initialize the pinned `opendbc_repo`, then run:

```sh
python3 tools/mdx/check_stock.py
(cd opendbc_repo && python3 -m pytest -q opendbc/car/honda/tests/test_mdx*.py)
```

See [vehicle-library checks](opendbc_repo/MDX-DEVELOPMENT.md) for the broader suite. The stock check reconstructs both upstream index manifests after verifying the exact reviewed changes. It works on shallow checkouts, rejects unexpected files and detects unstaged modifications. Check with a clean working tree. For any upstream change, independently compare the new upstream trees and reviewed MDX patches before changing the pins. The upstream digest can be reproduced by running `git ls-files --stage -z | sha256sum` in a clean checkout of each pinned upstream commit.

The reference is **unmodified sunnypilot 1.0 driving behavior**, not an exact copy of the earlier comma release tag. The inherited Scarab pointer, Standard personality default, planner, following and stopped gaps, acceleration/jerk, launch behavior, pedal calibration and model selection are unchanged. The check covers source and Git LFS pointers, not downloaded model bytes, active device settings or inference.

## Working-MDX startup port

The vehicle library now runs the classic MDX receive logic inside the real 1.0 `CarInterface.update` path. It distinguishes stock traffic from TX echoes, watches the correct split bus and keeps raw cruise faults visible in both longitudinal modes. It does not infer physical relay status. The previous working branch is a reference, not a dependency. No pedal overrides, board permission changes, fault masking or diagnostic clearing are included.

A separate clocked simulation consumes those inputs and independently stamped synthetic safety/relay samples. Unlike the trace reader, it predicts timing without being supplied the handoff event. **Its outputs are hypothetical timestamps and counts, not CAN commands.** No active cutover is connected. The ARM head also runs the packaged MDX tests and 18 isolated `Car.step` calls using the real CAN serialization functions, fixture state, a mocked publisher and a trap on control calls. No process entry point, live transport or ECU is started. This checks software wiring, not vehicle operation, low-speed steering or fault recovery.

## Before any device trial

- Reconcile with a stable 1.0-based sunnypilot release. Verify complete build, LFS assets, all submodules, storage, power and an independent recovery plan. The launcher can update AGNOS and reboot; starting it is not a dry run.
- Verify persisted personality, active bundle/runner, control mode and other user overrides. Source defaults do not reset a device. Do not auto-reset preferences.
- Require real trace, bench, safety and controlled validation before active use. On this platform stock ACC differs from Alpha Longitudinal, which can disable factory collision mitigation including automatic emergency braking and forward collision warnings. This branch does not enable that transition.

## Why the historical handoff cannot be connected as-is

The 1.0 Honda safety policy does not permit the working fork's delayed diagnostic pair in Honda mode. A successful build, a `ControlsReady` request, simulated slots or an application send intent are not authorization or evidence of transmission. The upstream task checks the request at 10 Hz; faster scheduling in a test fixture cannot change the policy or guarantee handoff timing. No firmware permissions, process scheduling or driving parameters were changed.

This revision keeps factory emergency-braking **reports** visible in passive vehicle state when a validated stock frame matches the upstream Bosch condition, including a same-batch clear. It cannot supply factory AEB, FCW or a visible user alert. Passive mode skips normal driving alerts. A board refusal invalidates startup evaluation, not the vehicle's MAIN state. The [vehicle-library evidence contract](opendbc_repo/MDX-DEVELOPMENT.md) describes required raw inputs, blocked counts and limits. The ARM probe covers these reports across serialization, with controls trapped throughout.

## Offline evidence contract

Do not use a boolean, CAN silence, an inferred fault-free state or a retimestamped delivery as an independent relay or safety reading. The replay observer requires separately tagged, increasing acquisition sequences and timestamps for both sources; missing evidence cannot qualify a start. Only tests manufacture synthetic samples. The recorder must establish real provenance, clock alignment and physical relay status. The reader cannot authenticate a fabricated source. The 30 ms screen is deliberately restrictive and **not** a vehicle requirement. A lower-rate log is insufficient for this test; do not interpolate it to manufacture readiness.

The branch-only ARM64 workflow runs on standard hosted ARM hardware with read-only repository access. It uses the pinned AGNOS userspace and release file selection, compiles the on-device runtime with the upstream warp compiler mock, and verifies six pinned precompiled model files. It does not start the manager, launch a vehicle interface, flash hardware, publish a build or retain a downloadable installer. A successful job is not a boot test or evidence of hardware inference.

The comparison build uses the previous passive revision. The new head also checks the OS Python environment separately from the build virtual environment. In the network-disabled ARM container only, it substitutes the missing device-tree name (`mici`), imports manager, vehicle, model and UI modules without calling their entry points, and runs upstream camera, turn-history and projection tests with tinygrad on CPU. No real device, display, bus, radio, identity, registration or persistent settings are supplied. A module import does not validate manager startup or display output.

## Initialization and restart checks

The classic MDX stays passive. The application invalidates a stale `ControlsReady` request detected after identification, checks the synchronous clear before announcing query completion or publishing fresh parameters, and stops construction if the request remains set. Even a direct or repeated controls-loop call is inhibited. The vehicle interface explicitly declines MDX startup and cleanup: neither is proof that the vehicle is in a particular state. No other platform's startup sequence or controller policy is changed.

This is **not** an atomic cross-process handshake. A stale request might already have been consumed by pandad. `initialized_prev` describes the application event stream, not a handoff. A stored `noOutput` configuration does not prove that the board entered that mode. In particular the normal passive path never issues the positive request the generic configuration reader expects. Never infer stock control from the absence of output.

The head job also runs `tools/mdx/check_startup.py` with a supplied synthetic car interface, real packaged parameter storage in temporary directories, two migration passes, serialized state reporting, and mocked sockets. It checks a cold constructor, a stale-flag restart fixture, failed-clear refusal and direct dispatch in both requested modes. It does not run the manager, vehicle identification, a real ECU, the updater or an OS boot. The original numeric personality in the test is deliberate: migration must not silently change an existing preference.
