"""
Which tags the operator wants to watch. Pure logic, no Pygame.

Rules:
  - Nothing selected (the default): every tag is shown and nothing beeps.
  - Once at least one tag is selected: only selected tags are shown, and
    only they beep when the sweep commits them.
  - Tags discovered after that start unselected, so they stay hidden until
    picked.
  - The selection is keyed by tag name and outlives the target itself: a
    selected tag that drops out (pruned) and comes back is still selected.
"""


class TagSelection:
    def __init__(self):
        self._discovered = set()   # every tag id seen this session
        self._selected = set()

    def observe(self, tid):
        """Record a tag id the data source reported."""
        self._discovered.add(tid)

    def discovered(self):
        """All tag ids seen this session, sorted by name."""
        return sorted(self._discovered)

    @property
    def active(self):
        """True once the operator has selected at least one tag."""
        return bool(self._selected)

    def count(self):
        return len(self._selected)

    def is_selected(self, tid):
        return tid in self._selected

    def toggle(self, tid):
        if tid in self._selected:
            self._selected.discard(tid)
        elif tid in self._discovered:
            self._selected.add(tid)

    def clear(self):
        """Back to the default: show everything, no beeping."""
        self._selected.clear()

    def is_visible(self, tid):
        return not self._selected or tid in self._selected

    def should_beep(self, tid):
        return tid in self._selected
