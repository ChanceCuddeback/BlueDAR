"""
AoA radar GUI -- entry point.

Run from the project root:

    python main.py                    # test mode (simulated data), the default
    python main.py --mode release     # real serial feed from the anchor

Pulls readings from a data source, advances the strobe, commits any target
the strobe crossed, then draws the frame.

Keys: Esc or Q to quit. On the touchscreen (no keyboard), tap the "X"
button in the bottom-right corner instead. The TAGS button (bottom-left)
opens the tag filter: nothing selected shows every tag silently; selecting
tags shows only those and beeps for them.
"""

import argparse
import sys
import pygame

import config
from radar.audio import CommitSound
from radar.display import RadarDisplay
from radar.selection import TagSelection
from radar.tag_menu import TagMenu
from radar.target import TargetManager
from radar.datasource import SimulatedSource, SerialSource


def parse_args():
    parser = argparse.ArgumentParser(description="AoA radar GUI")
    parser.add_argument(
        "--mode", choices=["test", "release"], default=config.MODE,
        help="test = simulated data, release = real serial feed "
             "(default: %(default)s)")
    parser.add_argument(
        "--port", default=config.SERIAL_PORT,
        help="serial port to use in release mode; omit to auto-detect "
             "(default: %(default)s)")
    parser.add_argument(
        "--baud", type=int, default=config.SERIAL_BAUD,
        help="serial baud rate to use in release mode (default: %(default)s)")
    return parser.parse_args()


def make_source(args):
    if args.mode == "release":
        return SerialSource(port=args.port, baud=args.baud)
    return SimulatedSource(n=3)


def make_screen():
    pygame.init()
    flags = pygame.FULLSCREEN if config.FULLSCREEN else 0
    screen = pygame.display.set_mode((config.SCREEN_W, config.SCREEN_H), flags)
    pygame.display.set_caption("AoA Radar")
    pygame.mouse.set_visible(not config.FULLSCREEN)
    return screen


def main():
    args = parse_args()
    try:
        source = make_source(args)
    except Exception as e:
        print(f"Can't start in {args.mode} mode: {e}", file=sys.stderr)
        sys.exit(1)

    screen = make_screen()
    clock = pygame.time.Clock()

    radar = RadarDisplay(screen)
    targets = TargetManager()
    commit_sound = CommitSound()
    selection = TagSelection()
    tag_menu = TagMenu(*screen.get_size())

    running = True
    while running:
        dt = clock.tick(config.TARGET_FPS) / 1000.0

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN and event.key in (
                    pygame.K_ESCAPE, pygame.K_q):
                running = False
            elif event.type == pygame.MOUSEBUTTONDOWN:
                if tag_menu.handle_tap(event.pos, selection):
                    continue
                if radar.quit_button_hit(event.pos):
                    running = False

        # 1) pull fresh readings into the target buffer
        for tid, az, el, rssi in source.poll():
            targets.update_target(tid, az, el, rssi)
            selection.observe(tid)

        # 2) advance the strobe; commit any target it crossed this frame.
        #    Only selected tags beep (none do while nothing is selected).
        radar.update_sweep(dt)
        for t in targets.targets():
            _, live_y = t.live_xy()
            if radar.crossed(live_y):
                t.commit()
                if selection.should_beep(t.tid):
                    commit_sound.play()

        # 3) decay + prune
        targets.decay(dt, config.BLIP_DECAY)
        targets.prune(config.TARGET_MAX_AGE)

        # 4) draw: only the tags the filter lets through, then the menu on top
        current = targets.targets()
        visible = [t for t in current if selection.is_visible(t.tid)]
        radar.render(visible, source.status(), selection.is_selected)
        tag_menu.draw(screen, selection, {t.tid for t in current})
        pygame.display.flip()

    pygame.quit()
    sys.exit(0)


if __name__ == "__main__":
    main()
