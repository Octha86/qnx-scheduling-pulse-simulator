"""Deterministic tick simulator of QNX Neutrino scheduling concepts.

Modelled (host-side teaching model, not the QNX kernel):
- 256 priority levels (higher number wins), strict preemption
- SCHED_FIFO / SCHED_RR (quantum = 4 ticks, mirroring 4 x clock period)
  / SCHED_SPORADIC (budget, replenishment period, low priority)
- mutex priority inheritance (toggleable, to show priority inversion)
- synchronous message passing: server inherits client's priority until reply
- pulses: queued, non-blocking, carry priority/code/value to a channel;
  the receiving thread handles a pulse at the pulse's priority

Deliberate simplifications are documented in docs/model-vs-qnx.md.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field

POLICIES = ("FIFO", "RR", "SPORADIC")
RR_QUANTUM = 4


@dataclass
class Thread:
    name: str
    priority: int
    policy: str = "FIFO"
    arrival: int = 0
    period: int | None = None
    deadline: int | None = None
    budget: int | None = None          # sporadic
    replenish: int | None = None       # sporadic period
    low_priority: int | None = None    # sporadic
    program: list = field(default_factory=list)

    # runtime
    pc: int = 0
    cpu_left: int = 0
    state: str = "pending"  # pending|ready|blocked|sleeping|done
    block_reason: str = ""
    wake_at: int | None = None
    seq: int = 0            # ready-queue order
    quantum_used: int = 0
    budget_left: int | None = None
    next_replenish: int | None = None
    boost: int = 0          # message/pulse inheritance boost
    job_start: int | None = None
    job_index: int = 0
    cpu_ticks: int = 0
    waiting_ticks: int = 0
    preemptions: int = 0
    completions: list = field(default_factory=list)
    deadline_misses: int = 0


class Simulator:
    def __init__(self, scenario: dict):
        self.name = scenario.get("name", "scenario")
        self.duration = int(scenario.get("duration", 60))
        self.inheritance = bool(scenario.get("mutex_priority_inheritance", True))
        self.threads: dict[str, Thread] = {}
        for spec in scenario["threads"]:
            t = Thread(
                name=spec["name"], priority=int(spec["priority"]),
                policy=spec.get("policy", "FIFO").upper(),
                arrival=int(spec.get("arrival", 0)),
                period=spec.get("period"), deadline=spec.get("deadline"),
                budget=spec.get("budget"), replenish=spec.get("replenish"),
                low_priority=spec.get("low_priority"),
                program=copy.deepcopy(spec.get("program", [])),
            )
            self._validate(t)
            self.threads[t.name] = t
        self.mutexes: dict[str, dict] = {}   # name -> {owner, waiters[]}
        self.channels: dict[str, list] = {}  # name -> queued pulses
        self.messages: dict[str, list] = {}  # server name -> queued clients
        self.trace: list[dict] = []          # {tick, running, events[]}
        self.events: list[dict] = []
        self.inversion_ticks = 0
        self._seq = 0

    @staticmethod
    def _validate(t: Thread):
        if not 0 <= t.priority <= 255:
            raise ValueError(f"{t.name}: priority {t.priority} outside 0..255")
        if t.policy not in POLICIES:
            raise ValueError(f"{t.name}: unknown policy {t.policy!r}")
        if t.policy == "SPORADIC" and (t.budget is None or t.replenish is None
                                       or t.low_priority is None):
            raise ValueError(f"{t.name}: SPORADIC needs budget/replenish/low_priority")

    # ---------- helpers ----------
    def _event(self, tick, kind, detail):
        self.events.append({"tick": tick, "kind": kind, "detail": detail})

    def _ready(self, t: Thread):
        t.state, t.block_reason = "ready", ""
        self._seq += 1
        t.seq = self._seq

    def effective_priority(self, t: Thread) -> int:
        prio = t.priority
        if t.policy == "SPORADIC" and t.budget_left is not None and t.budget_left <= 0:
            prio = t.low_priority
        prio = max(prio, t.boost)
        if self.inheritance:
            for m in self.mutexes.values():
                if m["owner"] == t.name and m["waiters"]:
                    prio = max(prio, max(self.threads[w].priority for w in m["waiters"]))
        return prio

    # ---------- zero-time ops ----------
    def _run_zero_ops(self, t: Thread, tick: int) -> bool:
        """Process ops until a cpu op / block / done. True if t may consume CPU."""
        while t.pc < len(t.program):
            op = t.program[t.pc]
            kind = op["op"]
            if kind == "cpu":
                if t.cpu_left == 0:
                    t.cpu_left = int(op["ticks"])
                return True
            if kind == "sleep":
                t.pc += 1
                t.state, t.wake_at = "sleeping", tick + int(op["ticks"])
                self._event(tick, "sleep", f"{t.name} sleeps {op['ticks']} ticks")
                return False
            if kind == "lock":
                m = self.mutexes.setdefault(op["mutex"], {"owner": None, "waiters": []})
                if m["owner"] in (None, t.name):
                    m["owner"] = t.name
                    t.pc += 1
                    self._event(tick, "lock", f"{t.name} locks {op['mutex']}")
                    continue
                if t.name not in m["waiters"]:
                    m["waiters"].append(t.name)
                t.state, t.block_reason = "blocked", f"mutex:{op['mutex']}"
                self._event(tick, "block",
                            f"{t.name} blocks on {op['mutex']} (owner {m['owner']})")
                return False
            if kind == "unlock":
                m = self.mutexes.get(op["mutex"], {"owner": None, "waiters": []})
                t.pc += 1
                if m["owner"] == t.name:
                    # hand to highest-priority waiter, FIFO among equals
                    nxt = max(m["waiters"], key=lambda w: self.threads[w].priority,
                              default=None)
                    m["owner"] = nxt
                    if nxt:
                        m["waiters"].remove(nxt)
                        w = self.threads[nxt]
                        w.pc += 1  # its lock op completes
                        self._ready(w)
                        self._event(tick, "unlock",
                                    f"{t.name} unlocks {op['mutex']} -> {nxt}")
                    else:
                        self._event(tick, "unlock", f"{t.name} unlocks {op['mutex']}")
                continue
            if kind == "send_pulse":
                pulse = {"code": op.get("code", 0), "value": op.get("value", 0),
                         "priority": int(op.get("priority", t.priority)),
                         "from": t.name, "tick": tick}
                self.channels.setdefault(op["channel"], []).append(pulse)
                t.pc += 1
                self._event(tick, "pulse",
                            f"{t.name} MsgSendPulse({op['channel']}, prio "
                            f"{pulse['priority']}, code {pulse['code']}, "
                            f"value {pulse['value']})")
                for other in self.threads.values():
                    if other.state == "blocked" and \
                            other.block_reason == f"receive:{op['channel']}":
                        # receiver wakes at the pulse's priority, so a
                        # high-priority pulse is handled promptly even by
                        # a normally low-priority server thread
                        other.boost = max(other.boost, pulse["priority"])
                        self._ready(other)
                continue
            if kind == "receive":
                queue = self.channels.setdefault(op["channel"], [])
                if queue:
                    pulse = queue.pop(0)
                    t.pc += 1
                    t.boost = max(t.boost, pulse["priority"])
                    self._event(tick, "receive",
                                f"{t.name} receives pulse code {pulse['code']} "
                                f"value {pulse['value']} from {pulse['from']} "
                                f"(handles at prio {self.effective_priority(t)})")
                    continue
                t.state, t.block_reason = "blocked", f"receive:{op['channel']}"
                return False
            if kind == "send_message":
                server = op["to"]
                self.messages.setdefault(server, []).append(t.name)
                t.pc += 1
                t.state, t.block_reason = "blocked", f"reply:{server}"
                self._event(tick, "message",
                            f"{t.name} MsgSend -> {server} (blocks for reply)")
                srv = self.threads[server]
                if srv.state == "blocked" and srv.block_reason == "receive_message":
                    self._ready(srv)
                return False
            if kind == "receive_message":
                queue = self.messages.setdefault(t.name, [])
                if queue:
                    client = queue.pop(0)
                    t.pc += 1
                    t.boost = max(t.boost, self.threads[client].priority)
                    t._serving = client  # type: ignore[attr-defined]
                    self._event(tick, "receive_message",
                                f"{t.name} MsgReceive from {client} "
                                f"(inherits prio {self.effective_priority(t)})")
                    continue
                t.state, t.block_reason = "blocked", "receive_message"
                return False
            if kind == "reply":
                t.pc += 1
                client_name = getattr(t, "_serving", None)
                t.boost = 0
                if client_name:
                    client = self.threads[client_name]
                    self._ready(client)
                    self._event(tick, "reply", f"{t.name} MsgReply -> {client_name}")
                    t._serving = None  # type: ignore[attr-defined]
                continue
            if kind == "clear_boost":
                t.pc += 1
                t.boost = 0
                continue
            raise ValueError(f"{t.name}: unknown op {kind!r}")
        # program finished
        self._finish_job(t, tick)
        return False

    def _finish_job(self, t: Thread, tick: int):
        if t.job_start is not None:
            response = tick - t.job_start
            t.completions.append({"job": t.job_index, "start": t.job_start,
                                  "finish": tick, "response": response})
            if t.deadline is not None and response > t.deadline:
                t.deadline_misses += 1
                self._event(tick, "deadline_miss",
                            f"{t.name} job {t.job_index} response {response} "
                            f"> deadline {t.deadline}")
            self._event(tick, "done", f"{t.name} job {t.job_index} done "
                                      f"(response {response})")
        t.job_start = None
        t.boost = 0
        if t.period:
            t.state = "pending"
            t.arrival = (t.arrival // t.period + 1) * t.period
            if t.arrival <= tick:
                t.arrival += t.period
            t.pc, t.cpu_left = 0, 0
            t.job_index += 1
        else:
            t.state = "done"

    # ---------- main loop ----------
    def run(self) -> dict:
        current: Thread | None = None
        for tick in range(self.duration):
            # arrivals, wakeups, sporadic replenishment
            for t in self.threads.values():
                if t.state == "pending" and tick >= t.arrival:
                    t.job_start = t.arrival
                    if t.policy == "SPORADIC" and t.budget_left is None:
                        t.budget_left = t.budget
                        t.next_replenish = tick + t.replenish
                    self._ready(t)
                    self._event(tick, "arrive", f"{t.name} ready "
                                                f"(prio {t.priority}, {t.policy})")
                if t.state == "sleeping" and tick >= (t.wake_at or 0):
                    self._ready(t)
                if t.policy == "SPORADIC" and t.next_replenish is not None \
                        and tick >= t.next_replenish:
                    t.budget_left = t.budget
                    t.next_replenish += t.replenish
                    self._event(tick, "replenish",
                                f"{t.name} sporadic budget replenished")
            # pick runner; loop because zero-ops may block the pick
            runner = None
            for _ in range(len(self.threads) + 2):
                ready = [t for t in self.threads.values() if t.state == "ready"]
                if not ready:
                    break
                # RR rotation: same effective priority, quantum exhausted
                if current is not None and current in ready \
                        and current.policy == "RR" \
                        and current.quantum_used >= RR_QUANTUM and any(
                            o is not current and
                            self.effective_priority(o) ==
                            self.effective_priority(current) for o in ready):
                    self._ready(current)  # to tail of its priority queue
                    current.quantum_used = 0
                    self._event(tick, "rr_rotate",
                                f"{current.name} quantum expired, rotates")
                    ready = [t for t in self.threads.values() if t.state == "ready"]
                pick = max(ready, key=lambda t: (self.effective_priority(t), -t.seq))
                if self._run_zero_ops(pick, tick):
                    runner = pick
                    break
                if pick is current:
                    current = None
            if runner is not None and current is not None and runner is not current \
                    and current.state == "ready":
                current.preemptions += 1
                current.quantum_used = 0
            # priority-inversion accounting
            blocked_on_mutex = [t for t in self.threads.values()
                                if t.state == "blocked"
                                and t.block_reason.startswith("mutex:")]
            if runner is not None and any(
                    self.effective_priority(b) > self.effective_priority(runner)
                    for b in blocked_on_mutex):
                self.inversion_ticks += 1
            for t in self.threads.values():
                if t.state == "ready" and t is not runner:
                    t.waiting_ticks += 1
            self.trace.append({"tick": tick,
                               "running": runner.name if runner else None})
            if runner is not None:
                runner.cpu_ticks += 1
                runner.quantum_used += 1
                runner.cpu_left -= 1
                if runner.policy == "SPORADIC" and runner.budget_left is not None \
                        and runner.budget_left > 0:
                    runner.budget_left -= 1
                    if runner.budget_left == 0:
                        self._event(tick + 1, "budget_exhausted",
                                    f"{runner.name} sporadic budget exhausted, "
                                    f"drops to prio {runner.low_priority}")
                if runner.cpu_left == 0:
                    runner.pc += 1
                    # let trailing zero-ops (unlock/reply/done) happen next
                    # tick via _run_zero_ops if still highest priority; but
                    # finish immediately if program ended to stamp response.
                    if runner.pc >= len(runner.program):
                        self._finish_job(runner, tick + 1)
                        runner = None
                current = runner
            else:
                current = None
            if all(t.state == "done" for t in self.threads.values()):
                break
        return self.report()

    def report(self) -> dict:
        return {
            "scenario": self.name,
            "mutex_priority_inheritance": self.inheritance,
            "ticks_simulated": len(self.trace),
            "priority_inversion_ticks": self.inversion_ticks,
            "threads": {
                t.name: {
                    "priority": t.priority, "policy": t.policy,
                    "cpu_ticks": t.cpu_ticks, "waiting_ticks": t.waiting_ticks,
                    "preemptions": t.preemptions,
                    "deadline_misses": t.deadline_misses,
                    "completions": t.completions,
                    "final_state": t.state,
                } for t in self.threads.values()
            },
            "events": self.events,
            "trace": self.trace,
        }
