# 4 — Sporadic budgets & message inheritance

Two more QNX rules that protect real-time work from bursty neighbours:

**Sporadic scheduling** gives a thread a budget at high priority; when
the budget runs out it drops to a low priority until replenishment.

```sh
PYTHONPATH=src python3 -m qnx_sim run sporadic-budget
```

`bursty_codec` (prio 30, budget 4 per 16 ticks) can never starve the
periodic `control` thread (prio 20, deadline 6): 4 jobs, 0 misses. Remove
the budget (set policy FIFO in a copy) and watch control miss.

**Message priority inheritance:** in synchronous `MsgSend`/`MsgReceive`,
the server runs at the client's priority until `MsgReply`.

```sh
PYTHONPATH=src python3 -m qnx_sim run message-inheritance
```

`server` (base 10) runs ahead of `mid_noise` (20) while serving
`client_high` (30) — no manual priority juggling, the kernel does it.

**Real QNX:** `SCHED_SPORADIC` with `sched_ss_*` fields in
`struct sched_param`; `MsgSend`/`MsgReceive`/`MsgReply` from
`<sys/neutrino.h>`. See `docs/qnx-reference.c`.
