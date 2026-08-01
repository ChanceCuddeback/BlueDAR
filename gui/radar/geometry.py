"""
Convert AoA angle + RSSI into screen pixel coordinates.

This is deliberately a *linear / cartesian* mapping to match the classic
sonar look (rectangular grid, strobe rising bottom -> top):

    x  <- angle    (left/right across the grid, 0 deg = center column)
    y  <- rssi     (near/strong = bottom, far/weak = top)

If you later want a true polar radar (blips clustering around an origin),
swap this module out -- everything else calls angle_rssi_to_screen() only.
"""

from config import (
    SCREEN_W, SCREEN_H, GRID_MARGIN, FOV_DEG, RSSI_NEAR, RSSI_FAR,
)


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def rssi_to_norm_distance(rssi):
    """Map RSSI (dBm) to normalized distance 0..1 (0 = near, 1 = far).

    RSSI is negative dBm; stronger (closer) is less negative. This is a
    crude linear map -- real RSSI->distance is noisy and non-linear, so
    smooth the input (EMA) and calibrate RSSI_NEAR/RSSI_FAR per environment.
    """
    span = (RSSI_NEAR - RSSI_FAR) or 1.0
    return clamp((RSSI_NEAR - rssi) / span, 0.0, 1.0)


def angle_rssi_to_screen(angle_deg, rssi):
    """Return (x, y) pixel coords for a target.

    angle_deg: -FOV/2 (far left) .. +FOV/2 (far right), 0 = straight ahead.
    """
    d = rssi_to_norm_distance(rssi)

    # horizontal: spread the FOV across the usable grid width
    half_fov = (FOV_DEG / 2.0) or 1.0
    ax = clamp(angle_deg / half_fov, -1.0, 1.0)          # -1..1
    usable_half_w = (SCREEN_W / 2.0) - GRID_MARGIN
    x = SCREEN_W / 2.0 + ax * usable_half_w

    # vertical: near (d=0) at bottom, far (d=1) at top
    top = GRID_MARGIN
    bottom = SCREEN_H - GRID_MARGIN
    y = bottom - d * (bottom - top)

    return x, y
