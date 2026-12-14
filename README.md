# QNX Scheduling & Pulse Simulator

A host-side, deterministic teaching simulator of **QNX Neutrino** thread
scheduling and pulse message passing — built for the QNX Global Hackathon
(Developer Tooling & Host Tools). It runs anywhere Python 3.10+ runs: no
QNX SDP, no hardware, no dependencies.

QNX scheduling is famously simple to state and subtle to reason about:
256 priority levels, strict preemption, per-thread FIFO / round-robin /
sporadic policies, priority inheritance on mutexes *and* on synchronous
messages, and pulses that wake a server at the pulse's own priority. This
tool lets you *see* those rules interact, tick by tick, before you ever
flash a target — and the bundled codelab turns each rule into a hands-on
experiment with the corresponding real QNX C API next to it.

## Quick start

```sh
PYTHONPATH=src python3 -m qnx_sim list
PYTHONPATH=src python3 -m qnx_sim run priority-inversion
PYTHONPATH=src python3 -m qnx_sim run priority-inversion --no-inheritance
PYTHONPATH=src python3 -m qnx_sim run pulse-timer --html report.html
PYTHONPATH=src python3 -m qnx_sim run sporadic-budget --json
```

Example output (`priority-inversion`, inheritance on vs. off):

```
low_logger   ##.#######............#     high_control response 10, 0 inversion ticks
high_control ..........###..........     --no-inheritance: response 19,
                                          15 inversion ticks, deadline missed
```

## What's modelled

| QNX concept | In the simulator |
|---|---|
| 256 priorities, strict preemption | higher number wins, immediate preemption |
| `SCHED_FIFO` | runs until it blocks or is preempted |
| `SCHED_RR` | rotates after a 4-tick quantum (4 × clock period) |
| `SCHED_SPORADIC` | execution budget, replenishment period, low priority when exhausted |
| Mutex priority inheritance | owner boosted to highest waiter's priority (toggleable) |
| Synchronous `MsgSend`/`MsgReceive`/`MsgReply` | server inherits client's priority until reply |
| Pulses (`MsgSendPulse`) | queued, non-blocking, carry priority/code/value; receiver wakes and handles at the pulse's priority |
| Periodic threads + deadlines | response times and deadline-miss counting |

Scenarios are small JSON files (see `examples/`): threads with priority,
policy, arrival/period/deadline, and a program of ops
(`cpu`, `sleep`, `lock`/`unlock`, `send_pulse`/`receive`,
`send_message`/`receive_message`/`reply`). Output is an ASCII Gantt,
per-thread metrics (cpu/wait/preemptions/response/deadline misses), an
event log, optional JSON, and a self-contained HTML timeline report.

## Codelab

Four guided lessons in [`codelab/`](codelab/), each pairing a simulator
experiment with the real QNX API it mirrors:

1. Priorities, FIFO vs. round-robin
2. Priority inversion and mutex inheritance
3. Pulses: timers and interrupt-style notifications
4. Sporadic budgets and message priority inheritance

## Honesty box

This is a *teaching model*, not the QNX kernel: single CPU, tick-quantised
time, simplified sporadic replenishment, no adaptive partitioning, no SMP.
Every simplification is listed in
[`docs/model-vs-qnx.md`](docs/model-vs-qnx.md), with pointers to the QNX
documentation each rule came from. [`docs/qnx-reference.c`](docs/qnx-reference.c)
shows how the same scenarios are written against the real Neutrino API.

## Tests

```sh
python3 -m unittest discover -s tests   # 8 tests
```

## License

MIT — see `LICENSE`.
