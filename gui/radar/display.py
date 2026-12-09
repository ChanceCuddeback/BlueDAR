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
    SWEEP_SPEED, TRAIL_FADE, FOV_AZ_DEG, FOV_EL_DEG,
    MASK_MIN_RADIUS, MASK_MAX_RADIUS, QUIT_BUTTON_SIZE,
    COL_BG, COL_GRID, COL_GRID_DIM, COL_BLIP, COL_SWEEP, COL_TEXT, COL_SELECTED,
    COL_STATUS_TEST, COL_STATUS_STANDBY, COL_STATUS_CONNECTED,
)

# data source status() value -> (label, color) for the top-right status box
STATUS_STYLES = {
    "test": ("TEST MODE", COL_STATUS_TEST),
    "standby": ("STANDBY", COL_STATUS_STANDBY),
    "connected": ("SERIAL LINK", COL_STATUS_CONNECTED),
}


class RadarDisplay:
    def __init__(self, surface):
        self.screen = surface
        self.w, self.h = surface.get_size()

        # persistent phosphor layer for the sweep afterglow
        self.trail = pygame.Surface((self.w, self.h), pygame.SRCALPHA)

        # static grid, rendered once
        self.grid = self._build_grid()

        self.font = pygame.font.SysFont("monospace", FONT_SIZE, bold=True)

        # on-screen quit button, bottom-right corner
        self.quit_rect = pygame.Rect(
            self.w - QUIT_BUTTON_SIZE - 4, self.h - QUIT_BUTTON_SIZE - 4,
            QUIT_BUTTON_SIZE, QUIT_BUTTON_SIZE)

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

        # emphasized center column = azimuth 0 (straight ahead)
        cx = round((x0 + x1) / 2)
        pygame.draw.line(g, COL_GRID, (cx, y0), (cx, y1), 1)

        # emphasized center row = elevation 0 (level)
        cy = round((y0 + y1) / 2)
        pygame.draw.line(g, COL_GRID, (x0, cy), (x1, cy), 1)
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
    def render(self, targets, status, is_selected=lambda tid: False):
        """Draw one frame. `targets` are the ones to show; selected ones
        (per `is_selected(tid)`) are drawn in COL_SELECTED."""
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
                self._draw_blip(t, COL_SELECTED if is_selected(t.tid) else COL_BLIP)

        # 5) HUD
        self._draw_hud()
        self._draw_status(status)
        self._draw_quit_button()

    def quit_button_hit(self, pos):
        """True if `pos` (a mouse/touch event position) hit the quit button."""
        return self.quit_rect.collidepoint(pos)

    def _draw_blip(self, t, base):
        b = t.brightness
        x, y = int(t.disp_x), int(t.disp_y)
        col = (int(base[0] * b), int(base[1] * b), int(base[2] * b))

        # tunnel-vision "hot/cold" reveal mask: tight and dim at baseline,
        # widening and brightening as the live RSSI improves relative to
        # this target's first (baseline) reading -- see Target.heat.
        heat = t.heat
        r = int(MASK_MIN_RADIUS + heat * (MASK_MAX_RADIUS - MASK_MIN_RADIUS))
        halo = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
        ga = int((60 + 90 * heat) * b)
        pygame.draw.circle(halo, (*base, ga), (r, r), r)
        pygame.draw.circle(halo, (*base, min(255, ga + 60)), (r, r), max(2, r // 2))
        self.screen.blit(halo, (x - r, y - r))

        pygame.draw.circle(self.screen, col, (x, y), 3)

        lbl = self.font.render(t.tid, True, col)
        self.screen.blit(lbl, (x + 6, y - 6))

    def _draw_hud(self):
        line = f"AoA RADAR  FOV {int(FOV_AZ_DEG)}x{int(FOV_EL_DEG)}"
        self.screen.blit(self.font.render(line, True, COL_TEXT), (6, 4))

    def _draw_status(self, status):
        """Top-right status box: TEST MODE / STANDBY / SERIAL LINK,
        reflecting the data source's live status() value."""
        label, col = STATUS_STYLES.get(status, ("UNKNOWN", COL_TEXT))
        text = self.font.render(label, True, col)
        pad = 4
        box_w = text.get_width() + pad * 2
        box_h = text.get_height() + pad * 2
        x = self.w - box_w - 6
        y = 4
        pygame.draw.rect(self.screen, COL_GRID_DIM, (x, y, box_w, box_h))
        pygame.draw.rect(self.screen, col, (x, y, box_w, box_h), 1)
        self.screen.blit(text, (x + pad, y + pad))

    def _draw_quit_button(self):
        pygame.draw.rect(self.screen, COL_GRID_DIM, self.quit_rect)
        pygame.draw.rect(self.screen, COL_GRID, self.quit_rect, 1)
        lbl = self.font.render("X", True, COL_TEXT)
        lx = self.quit_rect.centerx - lbl.get_width() // 2
        ly = self.quit_rect.centery - lbl.get_height() // 2
        self.screen.blit(lbl, (lx, ly))
