"""
Touch "dropdown" for choosing which tags are shown (see selection.py).

A TAGS button sits in the bottom-left corner. Tapping it opens a panel of
big rows, one per discovered tag (names only), plus an ALL row that clears
the selection. Tapping a row toggles that tag; tapping outside the panel or
the TAGS button again closes it. Sized for a small resistive touchscreen:
rows are TAG_ROW_H tall, and repeat taps within UI_TAP_DEBOUNCE seconds are
ignored so a jittery press doesn't toggle twice.
"""

import math
import time

import pygame

from config import (
    UI_FONT_SIZE, TAGS_BUTTON_W, TAGS_BUTTON_H, TAG_ROW_H, TAG_COL_W,
    UI_TAP_DEBOUNCE, COL_BG, COL_GRID, COL_GRID_DIM, COL_TEXT, COL_SELECTED, COL_UNSELECTED,
)

_PAD = 4
ALL = object()      # row key for the "show all" row
_MORE = object()    # row key for the "+N" overflow cell (not tappable)


def _dim(col, k):
    return tuple(int(c * k) for c in col)


class TagMenu:
    def __init__(self, screen_w, screen_h):
        self.w, self.h = screen_w, screen_h
        self.font = pygame.font.SysFont("monospace", UI_FONT_SIZE, bold=True)
        self.small_font = pygame.font.SysFont(
            "monospace", max(10, UI_FONT_SIZE - 5), bold=True)
        self.button_rect = pygame.Rect(
            _PAD, screen_h - TAGS_BUTTON_H - _PAD, TAGS_BUTTON_W, TAGS_BUTTON_H)
        self.open = False
        self._rows = []          # [(rect, key)] as last drawn
        self._panel = None       # panel rect as last drawn
        self._last_tap = 0.0

    # --- input ---------------------------------------------------------
    def handle_tap(self, pos, selection):
        """Handle a tap. Returns True if the menu used it (don't pass it on)."""
        now = time.monotonic()
        on_button = self.button_rect.collidepoint(pos)
        in_panel = self.open and self._panel is not None and self._panel.collidepoint(pos)
        if not (on_button or self.open):
            return False
        if now - self._last_tap < UI_TAP_DEBOUNCE:
            return True
        self._last_tap = now

        if on_button:
            self.open = not self.open
        elif in_panel:
            for rect, key in self._rows:
                if rect.collidepoint(pos):
                    if key is ALL:
                        selection.clear()
                    elif key is not _MORE:
                        selection.toggle(key)
                    break
        else:
            self.open = False      # tap outside the panel closes it
        return True

    # --- layout --------------------------------------------------------
    def _layout(self, selection):
        items = [ALL] + selection.discovered()
        top_limit = _PAD
        bottom = self.button_rect.top - _PAD
        rows_per_col = max(1, (bottom - top_limit) // TAG_ROW_H)
        max_cols = max(1, (self.w - 2 * _PAD) // TAG_COL_W)
        capacity = rows_per_col * max_cols
        if len(items) > capacity:
            hidden = len(items) - (capacity - 1)
            items = items[:capacity - 1] + [_MORE]
        else:
            hidden = 0
        cols = math.ceil(len(items) / rows_per_col)
        rows_used = min(len(items), rows_per_col)

        panel = pygame.Rect(_PAD, bottom - rows_used * TAG_ROW_H,
                            cols * TAG_COL_W, rows_used * TAG_ROW_H)
        rows = []
        for i, key in enumerate(items):
            c, r = divmod(i, rows_per_col)
            rect = pygame.Rect(panel.x + c * TAG_COL_W + 2, panel.y + r * TAG_ROW_H + 2,
                               TAG_COL_W - 4, TAG_ROW_H - 4)
            rows.append((rect, key))
        return panel, rows, hidden

    # --- drawing -------------------------------------------------------
    def _text(self, surface, text, col, rect):
        """Centered text; drops to the small font if it doesn't fit."""
        img = self.font.render(text, True, col)
        if img.get_width() > rect.width - 6:
            img = self.small_font.render(text, True, col)
        surface.blit(img, (rect.centerx - img.get_width() // 2,
                           rect.centery - img.get_height() // 2))

    def draw(self, surface, selection, present):
        """Draw the TAGS button and, if open, the panel.

        present: set of tag ids currently being tracked (others are drawn dim).
        """
        # TAGS button: bright green with a count while a selection is active
        if selection.active:
            label, col = f"TAGS {selection.count()}", COL_SELECTED
        else:
            label, col = "TAGS", COL_TEXT
        pygame.draw.rect(surface, _dim(col, 0.25) if self.open else COL_GRID_DIM,
                         self.button_rect)
        pygame.draw.rect(surface, col, self.button_rect, 1)
        self._text(surface, label, col, self.button_rect)

        if not self.open:
            self._panel, self._rows = None, []
            return

        panel, rows, hidden = self._layout(selection)
        self._panel, self._rows = panel, rows
        pygame.draw.rect(surface, COL_BG, panel.inflate(4, 4))
        pygame.draw.rect(surface, COL_GRID, panel.inflate(4, 4), 1)

        for rect, key in rows:
            if key is ALL:
                on = not selection.active
                col = COL_TEXT
                text = "ALL"
            elif key is _MORE:
                self._text(surface, f"+{hidden} more", COL_GRID_DIM, rect)
                continue
            else:
                on = selection.is_selected(key)
                col = COL_SELECTED if on else COL_UNSELECTED
                if key not in present:
                    col = _dim(col, 0.5)      # discovered but not seen lately
                text = key
            pygame.draw.rect(surface, _dim(col, 0.3) if on else COL_BG, rect)
            pygame.draw.rect(surface, col, rect, 2 if on else 1)
            self._text(surface, text, col, rect)
