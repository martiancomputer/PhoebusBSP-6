# PhoebusBSP-6 retirement notice

**Status: end of life, effective 2026-12-12.**

PhoebusBSP-6 is retired. Active RTL9607C / RTL9607Cv2 firmware development,
hardware validation and ongoing fixes continue in
[PhoebusBSP-7](https://github.com/martiancomputer/PhoebusBSP-7), with shared code
maintained in [Phoebus-SDK](https://github.com/martiancomputer/Phoebus-SDK).

## What retirement means

- No further maintained BSP-6 firmware releases are planned.
- Security fixes, driver updates and new features are not routinely backported.
- Current SDK changes are not automatically validated with the old 6.18 overlay.
- Historical boot or throughput results do not establish present-day security,
  compatibility or long-term reliability.
- Source, documentation, tags and history are retained for reference and study.

This is the retirement of **this board-support project**, not a statement about
the upstream Linux 6.18 support lifecycle.

## Moving forward

Use BSP-7 for new installations and development. Review its current board support,
bootloader requirements, persistent-storage layout and recovery instructions.
Do not treat a BSP-7 image as an interchangeable upgrade for an old BSP-6 storage
layout. Preserve an independently verified recovery route and migrate saved
configuration and identities using the supported firmware workflow.

Historical build and hardware notes remain in this repository. They are retained
to explain the original bring-up and are not instructions for a maintained release.
