"""Shared SimPy kernel for agent scenarios: sensors, agent steps, crosslink delivery.

One *driver* process runs every simulation tick and calls, in this fixed order:

1. navigation fixes (when due), from truth + ``sensors`` noise;
2. an optional scenario hook (e.g. housekeeping and plan execution);
3. ``agent.step(t)`` for every agent in ID order; outbound messages are offered
   to the network immediately.

Each delivery is its own SimPy process that wakes at its arrival time. Time is
integer nanoseconds; ties between a delivery and the driver at the same instant
are resolved by SimPy's scheduling order, which is deterministic.

Agents' log entries are recorded as events after every delivery and every
tick, with the agent as the source.
"""

from __future__ import annotations

from collections.abc import Callable, Generator
from dataclasses import replace
from typing import Any

import networkx as nx
import numpy as np
import simpy

from astramesh.agents.agent import REJECT_REASONS, SpacecraftAgent
from astramesh.agents.packets import NavigationFix
from astramesh.communications.messages import Delivery, Message, MessageType
from astramesh.communications.network import LinkModel, connectivity_graph, transmit
from astramesh.core.events import EventLog
from astramesh.faults.schedule import FaultSchedule


class AgentKernel:
    def __init__(
        self,
        *,
        positions_m: np.ndarray,  # (n_t, n_sc, 6) truth states on the tick grid
        ids: list[str],
        agents: dict[str, SpacecraftAgent],
        links: LinkModel,
        sensors: np.random.Generator,
        comms: np.random.Generator,
        log: EventLog,
        step_ns: int,
        end_ns: int,
        nav_interval_ns: int,
        nav_sigma_r_m: float,
        nav_sigma_v_mps: float,
        faults: FaultSchedule | None = None,
        keep_trace: bool = True,
    ) -> None:
        self.y = positions_m
        self.ids = ids
        self.agents = agents
        self.links = links
        self.sensors, self.comms = sensors, comms
        self.log = log
        self.step_ns, self.end_ns = step_ns, end_ns
        self.nav_interval_ns = nav_interval_ns
        self.nav_sigma_r_m, self.nav_sigma_v_mps = nav_sigma_r_m, nav_sigma_v_mps
        self.env = simpy.Environment(initial_time=0)
        self.trace: list[dict[str, Any]] = []  # stays empty with keep_trace=False (DL-195)
        self._gaps = None if keep_trace else StatusGaps(end_ns)
        self._epoch: tuple[int, nx.DiGraph, int, bool] | None = None
        self.counts = dict.fromkeys(
            ("sent", "linked", "lost", "unreachable", "delivered", "duplicates_injected",
             "bytes_sent", "in_flight_at_end"),
            0,
        )  # fmt: skip
        self.graph_stats = {"epochs": 0, "fully_connected": 0, "min_edges": 10**9, "max_edges": 0}
        self._prev_edges: set[tuple[str, str]] | None = None
        self.faults = faults if faults else None  # None when no faults: unchanged code path
        if self.faults is not None:
            self.counts["suppressed_radio_off"] = 0
            self.counts["dropped_receiver_down"] = 0
        # S06 (DL-146): the last status fields each sender reported before a stale_status
        # fault; kept only when such a fault exists, so other runs take the unchanged path
        self._stale_fields: dict[str, dict[str, Any]] | None = (
            {} if self.faults is not None and self.faults.has_stale_status else None
        )

    # -- events -------------------------------------------------------------------
    def record(self, t_ns: int, source: str, kind: str, data: dict[str, Any]) -> None:
        self.log.record(tick=t_ns // self.step_ns, time_ns=t_ns, source=source, kind=kind,
                        data=data)  # fmt: skip

    def flush_agent_log(self, a: str, t_ns: int) -> list[dict[str, Any]]:
        entries = self.agents[a].drain_log()
        for e in entries:
            data = {k: v for k, v in e.items() if k != "kind"}
            kind = e["kind"]
            if kind == "message_rejected":
                data = dict(e)  # keep the increment-1 event payload (includes "kind")
            self.record(t_ns, a, kind, data)
        return entries

    def _note(self, e: dict[str, Any]) -> None:
        if self._gaps is None:
            self.trace.append(e)
        else:  # millions of records in a long run of a large fleet: keep what the summary needs
            self._gaps.add(e)

    # -- network ------------------------------------------------------------------
    def _links_at(self, t_ns: int) -> tuple[nx.DiGraph, int, bool]:
        """G(t), its number of edges, and whether it is strongly connected. Without faults it
        depends on the tick only, so all messages of a tick share it (DL-195)."""
        k = t_ns // self.step_ns
        if self.faults is None and self._epoch is not None and self._epoch[0] == k:
            return self._epoch[1:]
        g = self._graph_at(t_ns)
        self._epoch = (k, g, g.number_of_edges(), bool(nx.is_strongly_connected(g)))
        return self._epoch[1:]

    def _graph_at(self, t_ns: int) -> nx.DiGraph:
        g = connectivity_graph(self.ids, self.y[t_ns // self.step_ns, :, :3], self.links)
        if self.faults is not None:  # partitions and radios that are off (truth)
            f = self.faults
            g.remove_edges_from([
                (a, b) for a, b in list(g.edges())
                if f.link_cut(a, b, t_ns) or not f.radio_up(a, t_ns) or not f.radio_up(b, t_ns)
            ])  # fmt: skip
        edges = set(g.edges())
        if self._prev_edges is not None:
            for e in sorted(edges - self._prev_edges):
                self.record(t_ns, "network", "link_up", {"from": e[0], "to": e[1]})
            for e in sorted(self._prev_edges - edges):
                self.record(t_ns, "network", "link_down", {"from": e[0], "to": e[1]})
        self._prev_edges = edges
        return g

    def _deliver(self, d: Delivery) -> Generator[simpy.Event, None, None]:
        yield self.env.timeout(d.delivered_ns - int(self.env.now))
        if self.faults is not None and not self.faults.radio_up(d.receiver, d.delivered_ns):
            self.counts["dropped_receiver_down"] += 1
            self._note({"t_ns": d.delivered_ns, "event": "deliver",
                               "sender": d.message.sender, "seq": d.message.seq,
                               "receiver": d.receiver, "result": "receiver_down"})  # fmt: skip
            return
        self.agents[d.receiver].receive_messages([d])
        entries = self.flush_agent_log(d.receiver, d.delivered_ns)
        rejected = [e for e in entries if e["kind"] == "message_rejected"]
        self.counts["delivered"] += 1
        result = rejected[0]["reason"] if rejected else "accepted"
        self._note({"t_ns": d.delivered_ns, "event": "deliver", "sender": d.message.sender,
                           "seq": d.message.seq, "receiver": d.receiver,
                           "result": result})  # fmt: skip

    def send(self, msg: Message, now: int) -> None:
        if self.faults is not None and not self.faults.radio_up(msg.sender, now):
            self.counts["suppressed_radio_off"] += 1
            self._note({"t_ns": now, "event": "send_suppressed", "sender": msg.sender,
                               "seq": msg.seq, "type": str(msg.msg_type)})  # fmt: skip
            return
        if self._stale_fields is not None and msg.msg_type is MessageType.STATUS:
            msg = self._stale_status(msg, now)
        g, n_edges, connected = self._links_at(now)
        gs, c = self.graph_stats, self.counts
        gs["epochs"] += 1
        gs["fully_connected"] += int(connected)
        gs["max_edges"] = max(gs["max_edges"], n_edges)
        gs["min_edges"] = min(gs["min_edges"], n_edges)
        out = transmit(msg, now_ns=now, graph=g, peers=self.ids, links=self.links, rng=self.comms)
        size = msg.size_bytes  # once per send: B3 payloads are large late in a run
        c["sent"] += 1
        c["bytes_sent"] += size
        c["linked"] += len(out.deliveries) + len(out.lost_to)
        c["lost"] += len(out.lost_to)
        c["unreachable"] += len(out.out_of_range)
        seen: set[str] = set()
        for d in out.deliveries:
            if d.receiver in seen:
                c["duplicates_injected"] += 1
                c["linked"] -= 1  # a duplicate is not an extra link attempt
            seen.add(d.receiver)
            if d.delivered_ns > self.end_ns:
                c["in_flight_at_end"] += 1
            self.env.process(self._deliver(d))
        self._note({"t_ns": now, "event": "send", "sender": msg.sender, "seq": msg.seq,
                           "type": str(msg.msg_type), "bytes": size,
                           "lost_to": list(out.lost_to),
                           "unreachable": list(out.out_of_range)})  # fmt: skip

    # -- driver ---------------------------------------------------------------------
    def _stale_status(self, msg: Message, now: int) -> Message:
        """S06 truth effect (DL-146): while ``stale_status`` covers the sender, its STATUS
        carries the mode and self-health of its last STATUS sent before the fault."""
        assert self.faults is not None
        assert self._stale_fields is not None
        keys = ("mode", "health", "payload")
        if not self.faults.status_stale(msg.sender, now):
            self._stale_fields[msg.sender] = {k: msg.payload[k] for k in keys if k in msg.payload}
            return msg
        old = self._stale_fields.get(msg.sender)
        if old is None:  # nothing reported before the fault: nothing to repeat
            return msg
        stale = replace(msg, payload={**msg.payload, **old})
        self._note({"t_ns": now, "event": "status_stale", "sender": msg.sender,
                           "seq": msg.seq, "true": {k: msg.payload.get(k) for k in old},
                           "sent": old})  # fmt: skip
        return stale

    def _nav_fixes(self, k: int, t: int) -> None:
        for j, a in enumerate(self.ids):
            dr = self.sensors.normal(0.0, 1.0, 3) * self.nav_sigma_r_m
            dv = self.sensors.normal(0.0, 1.0, 3) * self.nav_sigma_v_mps
            r = self.y[k, j, :3] + dr
            v = self.y[k, j, 3:] + dv
            if self.faults is not None and self.faults.unavailable(a, t):
                continue  # noise drawn anyway, so other agents' streams are unaffected
            self.agents[a].observe(NavigationFix(
                t_ns=t,
                r_m=(float(r[0]), float(r[1]), float(r[2])),
                v_mps=(float(v[0]), float(v[1]), float(v[2])),
                sigma_r_m=self.nav_sigma_r_m,
                sigma_v_mps=self.nav_sigma_v_mps,
            ))  # fmt: skip

    def run(self, tick_hook: Callable[[int, int], None] | None = None) -> None:
        def driver() -> Generator[simpy.Event, None, None]:
            k = 0
            while k * self.step_ns <= self.end_ns:
                t = k * self.step_ns
                if t % self.nav_interval_ns == 0:
                    self._nav_fixes(k, t)
                if tick_hook is not None:
                    tick_hook(k, t)
                for a in self.ids:
                    if self.faults is not None and self.faults.unavailable(a, t):
                        continue  # a completely unavailable spacecraft does nothing
                    for msg in self.agents[a].step(t):
                        self.send(msg, t)
                    self.flush_agent_log(a, t)
                k += 1
                yield self.env.timeout(self.step_ns)

        self.env.process(driver())
        self.env.run(until=self.end_ns + 1)

    # -- summaries --------------------------------------------------------------------
    def network_summary(self) -> dict[str, Any]:
        gs = self.graph_stats
        return {
            "model": "LOS + range, one hop, fixed delay, Bernoulli loss/duplication",
            **self.counts,
            "delivered_within_scenario": self.counts["delivered"],
            "status_epochs": gs["epochs"],
            "fully_connected_epochs": gs["fully_connected"],
            "min_directed_edges": gs["min_edges"],
            "max_directed_edges": gs["max_edges"],
        }

    def agents_summary(self) -> dict[str, Any]:
        rejected = {a: self.agents[a].rejected_counts() for a in self.ids}
        return {
            "agents": {
                a: {
                    "accepted": self.agents[a].n_accepted,
                    "rejected": rejected[a],
                    "plan_version": self.agents[a].plan_version,
                    "peers": self.agents[a].peer_view(),
                }
                for a in self.ids
            },
            "rejected_total": {r: sum(rejected[a][r] for a in self.ids) for r in REJECT_REASONS},
            "max_status_gap_s": (
                max_status_gaps(self.trace, self.ids, self.end_ns)
                if self._gaps is None
                else self._gaps.result(self.ids)
            ),
        }


class StatusGaps:
    """Longest interval [s] between accepted status deliveries, per receiver<-sender pair."""

    def __init__(self, end_ns: int) -> None:
        self.end_ns = end_ns
        self._last: dict[tuple[str, str], int] = {}
        self._gap: dict[tuple[str, str], int] = {}

    def add(self, e: dict[str, Any]) -> None:
        if e["event"] == "deliver" and e["result"] == "accepted" and e["t_ns"] <= self.end_ns:
            key = (e["receiver"], e["sender"])
            prev = self._last.get(key, 0)
            self._gap[key] = max(self._gap.get(key, 0), e["t_ns"] - prev)
            self._last[key] = e["t_ns"]

    def result(self, ids: list[str]) -> dict[str, float]:
        end = self.end_ns
        return {
            f"{r}<-{s}": max(self._gap.get((r, s), end), end - self._last.get((r, s), 0)) / 1e9
            for r in ids for s in ids if r != s
        }  # fmt: skip


def max_status_gaps(trace: list[dict[str, Any]], ids: list[str], end_ns: int) -> dict[str, float]:
    """``StatusGaps`` of a whole trace."""
    gaps = StatusGaps(end_ns)
    for e in trace:
        gaps.add(e)
    return gaps.result(ids)
