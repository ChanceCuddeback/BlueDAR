"""
Targets and their lifecycle.

The core radar idea: fresh azimuth/elevation/RSSI readings flow in
continuously via update_target(), but a blip only MOVES on screen when the
sweep line crosses it. Between passes the blip holds its last position and
fades -- the classic "stale until swept" behavior.

    data source --update_target()-->  live az/el/rssi   (updated freely)
    sweep crosses target ----------->  commit()          (blip snaps here)
    every frame -------------------->  decay()           (blip dims)

RSSI is not used for position. Each target latches its first-ever RSSI
reading as a baseline the moment it's first seen; `heat` (0..1) then tracks,
live, how much the current reading has improved relative to that baseline --
a "hotter/colder" indicator (see Target.heat) that drives a tunnel-vision
style reveal mask in display.py instead of an absolute RSSI readout.
"""

import time
from dataclasses import dataclass, field

from radar.geometry import az_el_to_screen, clamp
from config import RSSI_HEAT_RANGE_DB


@dataclass
class Target:
    tid: str
    azimuth_deg: float                # latest live azimuth reading
    elevation_deg: float              # latest live elevation reading
    rssi: float                       # latest live RSSI reading
    baseline_rssi: float              # RSSI the first time this tid was seen

    # committed on-screen state (only touched by commit())
    disp_x: float = 0.0
    disp_y: float = 0.0
    brightness: float = 0.0          # 0..1, refreshed to 1.0 on sweep, decays
    committed: bool = False
    last_seen: float = field(default_factory=time.time)

    def live_xy(self):
        """Where this target WOULD be plotted from its latest reading."""
        return az_el_to_screen(self.azimuth_deg, self.elevation_deg)

    @property
    def heat(self):
        """0..1 "hotter/colder" indicator vs this target's baseline RSSI.

        Positive dB improvement over the latched baseline warms it up;
        it cools back down again if the signal weakens.
        """
        improvement = self.rssi - self.baseline_rssi
        return clamp(improvement / RSSI_HEAT_RANGE_DB, 0.0, 1.0)

    def commit(self):
        """Snap the visible blip to the live position and light it up.

        Called when the sweep crosses the target's live position.
        """
        self.disp_x, self.disp_y = self.live_xy()
        self.brightness = 1.0
        self.committed = True


class TargetManager:
    """Owns the set of tracked targets keyed by id."""

    def __init__(self):
        self._targets = {}

    def update_target(self, tid, azimuth_deg, elevation_deg, rssi):
        """Feed one fresh reading. Does NOT move the blip -- the sweep does.

        This is the main hook a data source calls.
        """
        t = self._targets.get(tid)
        if t is None:
            self._targets[tid] = Target(
                tid, azimuth_deg, elevation_deg, rssi, baseline_rssi=rssi)
        else:
            t.azimuth_deg = azimuth_deg
            t.elevation_deg = elevation_deg
            t.rssi = rssi
            t.last_seen = time.time()

    def remove_target(self, tid):
        self._targets.pop(tid, None)

    def targets(self):
        return list(self._targets.values())

    def decay(self, dt, rate):
        """Dim every blip by `rate` per second."""
        for t in self._targets.values():
            t.brightness = max(0.0, t.brightness - rate * dt)

    def prune(self, max_age):
        """Drop targets that haven't produced a reading in a while."""
        now = time.time()
        stale = [tid for tid, t in self._targets.items()
                 if now - t.last_seen > max_age]
        for tid in stale:
            del self._targets[tid]
