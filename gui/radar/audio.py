"""
Sound effects. Currently just the commit "blip" -- played once each time a
target's blip is committed (see Target.commit() / main.py's loop).

Loading/playback failures (no audio device, missing file, unplugged
speaker) are non-fatal: they're logged once and CommitSound.play() becomes
a no-op, so a bad or absent audio setup never takes down the radar display.
"""

import os

import pygame

from config import SOUND_ENABLED, SOUND_FILE, SOUND_VOLUME

_ASSET_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class CommitSound:
    def __init__(self):
        self._sound = None
        if not SOUND_ENABLED:
            return
        path = os.path.join(_ASSET_DIR, SOUND_FILE)
        try:
            pygame.mixer.init()
            self._sound = pygame.mixer.Sound(path)
            self._sound.set_volume(SOUND_VOLUME)
        except (pygame.error, FileNotFoundError) as e:
            print(f"Sound disabled -- couldn't load {path}: {e}")
            self._sound = None

    def play(self):
        if self._sound is not None:
            self._sound.play()
