"""
Convert azimuth + elevation into screen pixel coordinates.

This is deliberately a *linear / cartesian* mapping to match the classic
sonar look (rectangular grid, strobe rising bottom -> top):

    x  <- azimuth      (left/right across the grid, 0 deg = straight ahead)
    y  <- elevation     (up/down the grid, 0 deg = level)

Readings outside the configured field of view are SATURATED (clamped) to
the nearest edge rather than dropped, so an out-of-frame target still shows
up pinned to the boundary instead of vanishing.

If you later want a true polar radar (blips clustering around an origin),
swap this module out -- everything else calls az_el_to_screen() only.
"""

from config import (
    SCREEN_W, SCREEN_H, GRID_MARGIN, FOV_AZ_DEG, FOV_EL_DEG,
)


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def az_el_to_screen(azimuth_deg, elevation_deg):
    """Return (x, y) pixel coords for a target, saturating out-of-frame angles.

    azimuth_deg:   -FOV_AZ/2 (far left) .. +FOV_AZ/2 (far right), 0 = ahead.
    elevation_deg: -FOV_EL/2 (down) .. +FOV_EL/2 (up), 0 = level.
    """
    # horizontal: spread the azimuth FOV across the usable grid width
    half_az = (FOV_AZ_DEG / 2.0) or 1.0
    ax = clamp(azimuth_deg / half_az, -1.0, 1.0)          # -1..1
    usable_half_w = (SCREEN_W / 2.0) - GRID_MARGIN
    x = SCREEN_W / 2.0 + ax * usable_half_w

    # vertical: spread the elevation FOV across the usable grid height,
    # +elevation (up) toward the top of the screen (smaller y)
    half_el = (FOV_EL_DEG / 2.0) or 1.0
    ae = clamp(elevation_deg / half_el, -1.0, 1.0)        # -1..1
    top = GRID_MARGIN
    bottom = SCREEN_H - GRID_MARGIN
    y = (bottom + top) / 2.0 - ae * ((bottom - top) / 2.0)

    return x, y
