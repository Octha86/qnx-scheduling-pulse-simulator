# 3 — Pulses: timers without blocking

A pulse is QNX's lightweight notification: queued, non-blocking, carrying
a priority, a code, and a value. Timers and interrupt handlers deliver
pulses so a server thread can react without polling — and the receiver
wakes at the pulse's priority, not its own base priority.

```sh
PYTHONPATH=src python3 -m qnx_sim run pulse-timer
PYTHONPATH=src python3 -m qnx_sim run pulse-timer --html pulse.html
```

`controller` sits at base priority 15, below `ui` (20) — yet each timer
pulse (priority 35) preempts `ui` immediately and the controller handles
it in 3 ticks. The sender never blocks; two pulses queue cleanly.

**Try it:** drop the pulse priority to 18. Now `ui` delays handling —
pulse priority is a design decision, not a detail. Raise the code/value
and watch them flow through the event log.

**Real QNX:** `ChannelCreate()`, `ConnectAttach()`,
`MsgSendPulse(coid, priority, code, value)`, `SIGEV_PULSE_INIT` for
timers, `InterruptAttachEvent()` for hardware. See `docs/qnx-reference.c`.
