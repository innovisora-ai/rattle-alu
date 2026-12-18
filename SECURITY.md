# Security and safe use

Report sensitive findings through [private vulnerability reporting](https://github.com/innovisora-ai/rattle-alu/security/advisories/new). If it is unavailable, request a private channel in a minimal issue. Keep credentials, proprietary designs, environment dumps and unredacted logs out of public reports. Include tool versions, a small synthetic reproducer and the affected revision. Support for the current main branch is best effort.

## Trust boundaries

- Treat source, HDL, testbenches, build scripts, caches and tool paths as trusted inputs. Review changes before running them. For external contributions, use a disposable environment without secrets, private mounts or device access.
- Setup fetches a specific Rattle commit, builds AnTT with its Cargo lockfile and verifies the downloaded XLS tools against SHA-256 digests. These checks bind downloads to the reviewed inputs. Review upstream provenance before updating a pin.
- Simulation compiles and runs native C++. The compiler evaluates AnTT. Neither step provides isolation. Keep build and cache directories private and avoid reusing them across trust boundaries.
- Synthesis uses a temporary directory. The YoWASP path explicitly mounts that job directory along with its runtime resources and scratch directory. Native Yosys runs with the caller's permissions.
- CI uses read-only repository access with checkout credentials disabled. Never run untrusted pull request code in a privileged workflow or on a machine connected to FPGA hardware.

## Hardware and correctness

This is a research prototype. The reference frontend does not check contracts or borrows. Equivalence checks cover specific transformations and binary logic models. They do not establish physical timing, board compatibility or a proof from Rattle source to silicon.

No programming command, board constraints or bitstream is supplied. Validate the device, I/O standards, pin assignments, electrical limits and timing in the board-specific flow before connecting this design to hardware.

## Modbus captures

Use synthetic frames in public reports. Treat real captures and decoded readings as private. The offline checker uses local input only. For sensitive data, prefer redirected stdin to a command-line argument that shell history might retain. CRC detects accidental transmission errors and provides no authentication. Validate frame boundaries, message semantics and device context separately. Do not use the example as a safety interlock.
