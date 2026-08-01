"""
All Pygame rendering for the radar.

Layers, drawn every frame:
  1. trail surface  -- persistent; the sweep is drawn onto it and slowly
                       subtracted away each frame (phosphor afterglow)
  2. grid surface   -- static, pre-rendered once
  3. blips          -- drawn at their current brightness
  4. HUD text

The sweep line moves bottom -> top. crossed() reports whether it passed a
given y this frame so the main loop can commit targets it swept over.
"""

import pygame

from config import (
    GRID_MARGIN, GRID_DIVS_X, GRID_DIVS_Y, FONT_SIZE,
    SWEEP_SPEED, TRAIL_FADE, FOV_DEG,
    COL_BG, COL_GRID, COL_GRID_DIM, COL_BLIP, COL_SWEEP, COL_TEXT,
)


class RadarDisplay:
    def __init__(self, surface, mode="test"):
        self.screen = surface
        self.w, self.h = surface.get_size()
        self.mode = mode

        # persistent phosphor layer for the sweep afterglow
        self.trail = pygame.Surface((self.w, self.h), pygame.SRCALPHA)

        # static grid, rendered once
        self.grid = self._build_grid()

        self.font = pygame.font.SysFont("monospace", FONT_SIZE, bold=True)

        # sweep starts at the bottom edge and rises
        self.sweep_y = self._gy1()
        self.prev_sweep_y = self.sweep_y

    # --- grid bounds -------------------------------------------------------
    def _gx0(self):
        return GRID_MARGIN

    def _gx1(self):
        return self.w - GRID_MARGIN

    def _gy0(self):
        return GRID_MARGIN

    def _gy1(self):
        return self.h - GRID_MARGIN

    def _build_grid(self):
        g = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
        x0, x1, y0, y1 = self._gx0(), self._gx1(), self._gy0(), self._gy1()

        # border
        pygame.draw.rect(g, COL_GRID, (x0, y0, x1 - x0, y1 - y0), 1)

        # inner divisions
        for i in range(1, GRID_DIVS_X):
            x = round(x0 + (x1 - x0) * i / GRID_DIVS_X)
            pygame.draw.line(g, COL_GRID_DIM, (x, y0), (x, y1), 1)
        for i in range(1, GRID_DIVS_Y):
            y = round(y0 + (y1 - y0) * i / GRID_DIVS_Y)
            pygame.draw.line(g, COL_GRID_DIM, (x0, y), (x1, y), 1)

        # emphasized center column = bearing 0 (straight ahead)
        cx = round((x0 + x1) / 2)
        pygame.draw.line(g, COL_GRID, (cx, y0), (cx, y1), 1)
        return g

    # --- sweep -------------------------------------------------------------
    def update_sweep(self, dt):
        """Advance the strobe. Returns True on the frame it wraps to bottom."""
        self.prev_sweep_y = self.sweep_y
        self.sweep_y -= SWEEP_SPEED * dt
        if self.sweep_y < self._gy0():
            self.sweep_y = self._gy1()
            self.prev_sweep_y = self._gy1()   # don't count the wrap as a crossing
            return True
        return False

    def crossed(self, target_y):
        """True if the sweep passed target_y during this frame (moving up)."""
        lo = min(self.prev_sweep_y, self.sweep_y)
        hi = max(self.prev_sweep_y, self.sweep_y)
        return lo <= target_y <= hi

    # --- render ------------------------------------------------------------
    def render(self, targets):
        # 1) phosphor decay: subtract a little from every channel (incl. alpha)
        self.trail.fill(
            (TRAIL_FADE, TRAIL_FADE, TRAIL_FADE, TRAIL_FADE),
            special_flags=pygame.BLEND_RGBA_SUB,
        )

        # 2) draw the bright sweep line onto the trail layer
        x0, x1 = self._gx0(), self._gx1()
        y = int(self.sweep_y)
        pygame.draw.line(self.trail, COL_SWEEP, (x0, y), (x1, y), 2)
        for k in range(1, 8):                 # short glow band under the line
            a = max(0, 90 - k * 12)
            pygame.draw.line(self.trail, (*COL_SWEEP, a),
                             (x0, y + k), (x1, y + k), 1)

        # 3) compose the frame
        self.screen.fill(COL_BG)
        self.screen.blit(self.grid, (0, 0))
        self.screen.blit(self.trail, (0, 0))

        # 4) blips
        for t in targets:
            if t.committed and t.brightness > 0.01:
                self._draw_blip(t)

        # 5) HUD
        self._draw_hud(targets)

    def _draw_blip(self, t):
        b = t.brightness
        x, y = int(t.disp_x), int(t.disp_y)
        col = (int(COL_BLIP[0] * b), int(COL_BLIP[1] * b), int(COL_BLIP[2] * b))

        # soft glow halo
        halo = pygame.Surface((24, 24), pygame.SRCALPHA)
        ga = int(120 * b)
        pygame.draw.circle(halo, (*COL_BLIP, ga), (12, 12), 10)
        pygame.draw.circle(halo, (*COL_BLIP, min(255, ga + 60)), (12, 12), 5)
        self.screen.blit(halo, (x - 12, y - 12))

        pygame.draw.circle(self.screen, col, (x, y), 3)

        lbl = self.font.render(t.tid, True, col)
        self.screen.blit(lbl, (x + 6, y - 6))

    def _draw_hud(self, targets):
        active = sum(1 for t in targets if t.committed and t.brightness > 0.05)
        lines = [
            f"AoA RADAR  FOV {int(FOV_DEG)}  [{self.mode.upper()}]",
            f"TARGETS {active}",
        ]
        yy = 4
        for ln in lines:
            self.screen.blit(self.font.render(ln, True, COL_TEXT), (6, yy))
            yy += FONT_SIZE + 2
