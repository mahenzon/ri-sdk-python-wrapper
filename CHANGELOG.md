# RI SDK changelog

## 1.2.1 (unreleased)

- Revalidate derived calibrations before SDK access. Retain the original command error if cleanup fails and the first adapter error if both connection attempts fail.
- Make the simulator report the same error codes as Linux SDK 1.0.0.405 for missing components, invalid links and non-forced shutdown after component creation.
- Protect symlinked cache entries and Python outputs during documentation refreshes. Reject invalid automatic buffer lengths and detect reordered same-type parameters in native headers.
- Serialize commands on each RoboHand. Concurrent turns now check the latest completed position against the joint limits. Closing waits for an in-flight command.
- Make relative `turn(0)` leave the joint untouched, even before its first move or after an error. Use `home()` or `move_to(0)` to request neutral.
- Reject out-of-range byte and signed 32-bit inputs before native dispatch. Invalid I²C addresses, register values and descriptors can no longer wrap to a different value.
- Reject nested RoboHand commands and shutdown during callbacks, copying live handles and invalid joint calibrations. Both examples require the full `--hardware` flag.
- Require plain filenames for SDK filename overrides. Use `library_filepath` to select an exact library path.
- Require boolean flags, reject embedded NUL characters in text inputs and check that sensor calibration values survive conversion to a finite 32-bit float without underflowing to zero.
- Prevent generator output collisions and preserve handwritten result modules. Verify cached types and URLs, and apply current description overrides during offline generation.

## 1.2.0

- Refresh all 86 Python bindings from the current RoboIntellect documentation. The generator now rejects wrong redirects, missing methods, duplicate names and unreviewed parameter changes before replacing files.
- Correct the native signatures against Linux RI SDK 1.0.0.405. Methods configure their signatures on first use. Eager setup is still available.
- Read model names from `device_model_list(...).model_list` and voltage from `sensor_voltage_sensor_voltage(...).voltage`. The old placeholder arguments remain accepted and are ignored.
- Fix the custom voltage sensor initialization order and preserve zero bytes and transfers longer than eight bytes. Empty transfers, invalid single-byte writes and impossible transfer counts now raise errors. Single-byte reads require the corresponding bulk-read symbol.
- Find both current and legacy native installations. Missing explicit paths now raise an error instead of loading another library.
- Add calibrated RoboHand controls and an opt-in simulator. Both example scripts simulate by default. Check the wiring, joint limits and neutral pulses before using `--hardware`.
- Move development and CI to uv. Hatchling still builds a typed wheel with no Python runtime dependencies. The native SDK and device drivers are separate installations.

The Linux ARM64 smoke test covered initialization, model discovery, error paths and shutdown. Physical motion, successful device transfers and the Windows DLL have not been tested on hardware.
