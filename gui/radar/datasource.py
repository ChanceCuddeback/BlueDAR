"""
Data sources feed azimuth + elevation + RSSI readings into the radar.

A source needs two things:
  poll()   -- list of (tid, azimuth_deg, elevation_deg, rssi) readings.
  status() -- a short string for the UI status box: "test", "standby", or
              "connected".

SimulatedSource runs with no hardware so you can develop the UI anywhere.
SerialSource opens the real anchor/tag link (e.g. a u-blox ANT-B10 anchor +
BLE 5.1 AoA tag) and tracks whether it's up, but the on-wire frame protocol
itself is still TODO -- see poll() below. UDPSource is an unstarted stub.
"""

import abc
import math
import random
import time

import serial


class DataSource(abc.ABC):
    @abc.abstractmethod
    def poll(self):
        """Return a list of (tid, azimuth_deg, elevation_deg, rssi) readings."""
        raise NotImplementedError

    @abc.abstractmethod
    def status(self):
        """Return a short status string for the UI: "test", "standby", or
        "connected"."""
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
                "az_amp": rng.uniform(20, 55),       # deg of azimuth swing
                "az_speed": rng.uniform(0.05, 0.25),
                "el_amp": rng.uniform(10, 28),        # deg of elevation swing
                "el_speed": rng.uniform(0.05, 0.20),
                "rssi_base": rng.uniform(-80, -50),
                "rssi_amp": rng.uniform(4, 12),
                "rssi_speed": rng.uniform(0.10, 0.40),
            })

    def poll(self):
        t = time.time() - self._t0
        out = []
        for b in self._bugs:
            az = b["az_amp"] * math.sin(b["az_speed"] * t + b["phase"])
            el = b["el_amp"] * math.sin(
                b["el_speed"] * t + b["phase"] + 1.7)   # phase-offset from az
            rssi = b["rssi_base"] + b["rssi_amp"] * math.sin(
                b["rssi_speed"] * t + b["phase"])
            out.append((b["tid"], az, el, rssi))
        return out

    def status(self):
        return "test"


class SerialSource(DataSource):
    """Reads azimuth/elevation/RSSI frames from the anchor/tag over serial.

    Opening the port and tracking link status (for the STANDBY / SERIAL LINK
    UI indicator) is implemented and retries in the background if the anchor
    isn't plugged in yet. The on-wire frame protocol itself is still TODO --
    see poll().
    """

    RECONNECT_INTERVAL = 2.0   # seconds between reconnect attempts while down

    def __init__(self, port, baud=115200):
        self._port_name = port
        self._baud = baud
        self._serial = None
        self._last_attempt = 0.0
        self._try_connect()

    def _try_connect(self):
        self._last_attempt = time.time()
        try:
            self._serial = serial.Serial(self._port_name, self._baud, timeout=0)
        except serial.SerialException:
            self._serial = None

    def status(self):
        return "connected" if self._serial is not None else "standby"

    def poll(self):
        if self._serial is None:
            if time.time() - self._last_attempt >= self.RECONNECT_INTERVAL:
                self._try_connect()
            return []

        # TODO: read available bytes, parse tid/azimuth/elevation/rssi
        # frames, keep a dict of the newest value per tid, and return them
        # as a list. Azimuth/elevation are in degrees (out-of-frame values
        # are fine as-is -- the display saturates them); smooth noisy RSSI
        # (EMA) before returning it, since Target.heat reacts to it
        # directly frame-to-frame. On a read error the anchor was likely
        # unplugged -- drop back to standby so the UI reflects it:
        #     self._serial.close(); self._serial = None
        return []


class UDPSource(DataSource):
    """TODO: receive JSON packets {"tid":..,"azimuth":..,"elevation":..,
    "rssi":..} over UDP.

    Use a non-blocking socket; drain all pending packets each poll() and
    return the latest value per tid.
    """

    def __init__(self, host="0.0.0.0", port=9000):
        raise NotImplementedError("Wire up a non-blocking UDP socket here.")

    def poll(self):
        return []

    def status(self):
        return "standby"
