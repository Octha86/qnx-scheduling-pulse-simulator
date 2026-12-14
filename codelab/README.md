# Codelab: QNX scheduling & pulses, hands-on

Four lessons, ~15 minutes each. Every lesson: run a scenario, predict the
timeline before you look, change one number, and read the real QNX API
that the simulator op mirrors. All commands from the repo root.

1. [Priorities, FIFO vs. round-robin](01-priorities-fifo-rr.md)
2. [Priority inversion & mutex inheritance](02-priority-inversion.md)
3. [Pulses: timers without blocking](03-pulses.md)
4. [Sporadic budgets & message inheritance](04-sporadic-and-messages.md)

Prerequisite: Python 3.10+. No QNX SDP needed for the simulator; the C
snippets are for reading (or for your QNX 8.0 target/QEMU image later).
