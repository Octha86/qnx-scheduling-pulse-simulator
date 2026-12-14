# 2 — Priority inversion & mutex inheritance

The classic failure: a low-priority thread holds a mutex, a high-priority
thread blocks on it, and a medium-priority thread — which needs neither —
runs and runs, indirectly delaying the high-priority thread.

```sh
PYTHONPATH=src python3 -m qnx_sim run priority-inversion
PYTHONPATH=src python3 -m qnx_sim run priority-inversion --no-inheritance
```

With inheritance (QNX's default behaviour) the mutex owner is boosted to
the waiter's priority: `high_control` responds in 10 ticks, 0 inversion
ticks. Without it, `mid_worker` barges in: response 19, 15 inversion
ticks, deadline missed. Same code, same priorities — only the kernel rule
changed.

**Try it:** lengthen `mid_worker` to 30 ticks and re-run both ways.
Inheritance bounds the inversion by the critical-section length; without
it, inversion is bounded by *unrelated* work — the Mars Pathfinder lesson.

**Real QNX:** `pthread_mutexattr_setprotocol(&attr, PTHREAD_PRIO_INHERIT)`
— the default protocol for QNX mutexes.
