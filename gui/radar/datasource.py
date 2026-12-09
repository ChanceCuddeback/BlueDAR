"""
Data sources feed azimuth + elevation + RSSI readings into the radar.

A source needs two things:
  poll()   -- list of (tid, azimuth_deg, elevation_deg, rssi) readings.
  status() -- a short string for the UI status box: "test", "standby", or
              "connected".

SimulatedSource runs with no hardware so you can develop the UI anywhere.
SerialSource reads the real anchor/tag link (a u-blox ANT-B10 anchor + BLE
5.1 AoA tag, "+UUDF:" frames over serial). UDPSource is an unstarted stub.
"""

import abc
import collections
import csv
import math
import random
import re
import time

import serial
from serial.tools import list_ports

from config import (
    SERIAL_PORT_INDEX, SERIAL_RECONNECT_INTERVAL, SERIAL_REFRESH_RATE,
    SERIAL_AVG_WINDOW,
)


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


def tag_label(tid):
    """Turn an anchor tag ID into the label shown on the radar.

    The anchor reports the tag's 6-byte Eddystone instance ID as 12 hex
    digits. RadarGun tags built with a name (tag.yaml / build.ps1 -Name) put
    that name there as ASCII, zero-padded: "424C55450000" -> "BLUE". Anything
    else is shown as-is. MAC-based IDs stay hex: a random static address
    starts with a byte >= 0xC0, which is never printable ASCII.
    """
    try:
        raw = bytes.fromhex(tid)
    except ValueError:
        return tid
    if len(raw) != 6:
        return tid
    text = raw.rstrip(b"\x00")
    if text and all(0x21 <= b <= 0x7E for b in text):
        return text.decode("ascii")
    return tid


def _natural_sort_key(device):
    """Sort "COM9" before "COM10", and "/dev/ttyUSB2" before ".../ttyUSB10"."""
    m = re.search(r"(\d+)$", device)
    return (device[:m.start()], int(m.group(1))) if m else (device, -1)


def _candidate_ports():
    """Serial ports that could plausibly be one of the anchor's 4 USB
    interfaces, in a stable order. Excludes the Pi's own built-in UART
    (ttyAMA*/serial0), which would otherwise throw off the "3rd port" index.
    """
    ports = [p.device for p in list_ports.comports()
             if "ttyAMA" not in p.device and "serial0" not in p.device]
    return sorted(ports, key=_natural_sort_key)


class SerialSource(DataSource):
    """Reads azimuth/elevation/RSSI frames from the anchor/tag over serial.

    Frames look like:
        +UUDF:<tid>,<rssi>,<azimuth>,<elevation>,<unused>,<channel>,
              <anchor_id>,<user_str>,<timestamp_ms>,<event_counter>

    The anchor sends far more of these than the display needs, and single
    readings are noisy, so each tid keeps a moving window of its readings
    from the last SERIAL_AVG_WINDOW seconds. Every SERIAL_REFRESH_RATE
    seconds poll() emits each tid's mean over its window. Old readings
    slide out as new ones arrive (no batch reset), so a moving tag is
    tracked without the lag and smear of averaging whole batches. A tid
    whose window has emptied is not emitted, so it ages out and is pruned.
    """

    def __init__(self, port=None, baud=115200):
        self._port_name = port          # None = auto-detect, see _resolve_port
        self._baud = baud
        self._serial = None
        self._last_attempt = 0.0
        self._line_buf = ""             # partial line, carried across polls
        self._readings = {}             # tid -> deque[(t, az, el, rssi)] within the window
        self._last_flush = time.time()
        self._try_connect()

    def _resolve_port(self):
        if self._port_name:
            return self._port_name
        ports = _candidate_ports()
        if len(ports) > SERIAL_PORT_INDEX:
            return ports[SERIAL_PORT_INDEX]
        return None

    def _try_connect(self):
        self._last_attempt = time.time()
        port = self._resolve_port()
        if port is None:
            self._serial = None
            return
        try:
            ser = serial.Serial(port, self._baud, timeout=0)
            ser.reset_input_buffer()
            ser.write(b"AT\r\n")
        except (serial.SerialException, OSError):
            self._serial = None
            return
        self._serial = ser
        self._line_buf = ""

    def status(self):
        return "connected" if self._serial is not None else "standby"

    def poll(self):
        if self._serial is None:
            if time.time() - self._last_attempt >= SERIAL_RECONNECT_INTERVAL:
                self._try_connect()
            return []

        try:
            n = self._serial.in_waiting
            data = self._serial.read(n) if n else b""
        except (serial.SerialException, OSError):
            self._serial.close()
            self._serial = None
            return []

        if data:
            self._line_buf += data.decode("utf-8", errors="ignore")
            while "\n" in self._line_buf:
                line, self._line_buf = self._line_buf.split("\n", 1)
                self._handle_line(line.strip())

        now = time.time()
        if now - self._last_flush < SERIAL_REFRESH_RATE:
            return []
        self._last_flush = now
        return self._flush()

    def _handle_line(self, line):
        if not line.startswith("+UUDF:"):
            return
        try:
            fields = next(csv.reader([line[len("+UUDF:"):]]))
            tid = tag_label(fields[0])
            rssi = float(fields[1])
            azimuth = float(fields[2])
            elevation = float(fields[3])
        except (StopIteration, ValueError, IndexError):
            return
        self._readings.setdefault(tid, collections.deque()).append(
            (time.time(), azimuth, elevation, rssi))

    def _flush(self):
        """Moving average per tid over the last SERIAL_AVG_WINDOW seconds."""
        cutoff = time.time() - SERIAL_AVG_WINDOW
        out = []
        for tid in list(self._readings):
            window = self._readings[tid]
            while window and window[0][0] < cutoff:
                window.popleft()
            if not window:
                del self._readings[tid]
                continue
            n = len(window)
            az = sum(r[1] for r in window) / n
            el = sum(r[2] for r in window) / n
            rssi = sum(r[3] for r in window) / n
            out.append((tid, az, el, rssi))
        return out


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
