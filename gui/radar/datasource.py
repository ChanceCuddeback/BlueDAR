"""
Data sources feed AoA + RSSI readings into the radar.

A source only needs one method, poll(), returning a list of
(tid, angle_deg, rssi) tuples with the latest reading per target.

SimulatedSource runs with no hardware so you can develop the UI anywhere.
SerialSource / UDPSource are stubs to fill in when the real feed exists
(e.g. frames from the u-blox ANT-B10 anchor + BLE 5.1 AoA tag).
"""

import abc
import math
import random
import time


class DataSource(abc.ABC):
    @abc.abstractmethod
    def poll(self):
        """Return a list of (tid, angle_deg, rssi) with the latest readings."""
        raise NotImplementedError


class SimulatedSource(DataSource):
    """A few wandering targets, for development without hardware."""

    def __init__(self, n=3, seed=None):
        rng = random.Random(seed)
        self._t0 = time.time()
        self._bugs = []
        for i in range(n):
            self._bugs.append({
                "tid": f"T{i + 1}",
                "phase": rng.uniform(0, math.tau),
                "ang_amp": rng.uniform(20, 55),      # deg of angular swing
                "ang_speed": rng.uniform(0.05, 0.25),
                "rssi_base": rng.uniform(-80, -50),
                "rssi_amp": rng.uniform(4, 12),
                "rssi_speed": rng.uniform(0.10, 0.40),
            })

    def poll(self):
        t = time.time() - self._t0
        out = []
        for b in self._bugs:
            angle = b["ang_amp"] * math.sin(b["ang_speed"] * t + b["phase"])
            rssi = b["rssi_base"] + b["rssi_amp"] * math.sin(
                b["rssi_speed"] * t + b["phase"])
            out.append((b["tid"], angle, rssi))
        return out


class SerialSource(DataSource):
    """TODO: parse AoA+RSSI frames from the anchor/tag over serial (pyserial).

    Expected shape once implemented: read a line, parse tid/angle/rssi,
    keep a dict of the newest value per tid, return it from poll().
    """

    def __init__(self, port, baud=115200):
        raise NotImplementedError("Wire up pyserial frame parsing here.")

    def poll(self):
        return []


class UDPSource(DataSource):
    """TODO: receive JSON packets {"tid":..,"angle":..,"rssi":..} over UDP.

    Use a non-blocking socket; drain all pending packets each poll() and
    return the latest value per tid.
    """

    def __init__(self, host="0.0.0.0", port=9000):
        raise NotImplementedError("Wire up a non-blocking UDP socket here.")

    def poll(self):
        return []
