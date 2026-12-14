# 1 — Priorities, FIFO vs. round-robin

QNX Neutrino has 256 priority levels; higher wins and preempts
immediately. FIFO vs. round-robin only decides between threads of *equal*
priority: FIFO runs until it blocks, RR rotates every 4 clock periods.

```sh
PYTHONPATH=src python3 -m qnx_sim run fifo-vs-rr
```

Predict first: `rr_a`/`rr_b` (prio 25) vs. `fifo_a`/`fifo_b` (prio 15) —
who runs first, and in what pattern? Then check the Gantt: the RR pair
alternates in 4-tick slices and finishes before either FIFO thread starts;
the FIFO pair then runs strictly one-after-the-other.

**Try it:** copy `examples/fifo-vs-rr.json`, raise `fifo_a` to priority
26. One number, and the whole timeline flips — that is strict priority
preemption. Set both RR threads to FIFO and watch fairness disappear.

**Real QNX:** `pthread_setschedparam(tid, SCHED_FIFO|SCHED_RR, &param)`
with `param.sched_priority`; see `docs/qnx-reference.c`.
