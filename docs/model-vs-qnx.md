# Model vs. real QNX Neutrino

Rules taken from QNX documentation (System Architecture guide, "Thread
scheduling"; Programmer's Guide, "Scheduling policies"; Neutrino Library
Reference for `sched_setscheduler`, `MsgSendPulse`, `ChannelCreate`):

- 256 priority levels; the ready queue is effectively one FIFO queue per
  priority; the highest-priority ready thread runs, and a newly ready
  higher-priority thread preempts immediately.
- FIFO and round-robin policies only matter among threads of *equal*
  priority. RR timeslices every 4 × the clock period (`ClockPeriod()`).
- Sporadic scheduling gives a thread an execution budget at its normal
  priority; when the budget is exhausted it drops to a low priority until
  replenishment.
- To prevent priority inversion the kernel temporarily boosts a mutex
  owner's priority (priority inheritance).
- In synchronous message passing, a server thread runs at the client's
  priority while working on the client's behalf.
- A pulse is a small, queued, non-blocking message carrying a priority, a
  code, and a value; timers and interrupt handlers typically deliver
  pulses (`SIGEV_PULSE_INIT`, `InterruptAttachEvent`).

## Deliberate simplifications

1. **Single CPU, tick time.** Real Neutrino is SMP and continuous-time;
   one tick here stands for one clock period.
2. **Sporadic replenishment is periodic and all-at-once**, not the
   kernel's exact replenishment accounting.
3. **Pulse handling boost** lasts until the scenario's `clear_boost` op;
   the kernel's exact priority handling around `MsgReceive` returning a
   pulse is more nuanced.
4. **No adaptive partitioning (APS)**, no partition inheritance, no
   `SCHED_OTHER` (which QNX documents as currently equivalent to RR).
5. **Mutexes are non-recursive** and unlock hands ownership directly to
   the highest-priority waiter.
6. Priorities are not range-checked against the unprivileged range;
   any 0–255 value is accepted so lessons can use wide spreads.

The simulator's job is to make the *rules* visible and testable on a host
machine. It makes no claim about timing on real QNX hardware.
