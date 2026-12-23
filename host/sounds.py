"""Sounds. The meter has no speaker, so the Mac plays them, and only if it was asked to with
`pipnik set sounds on`."""

import subprocess
import threading

FINISHED, WAITING = "Purr", "Ping"  # two of the alert sounds that come with macOS


def play(name, volume=1):
    """Plays a sound without waiting for it to end."""

    def run():
        command = ["/usr/bin/afplay", "-v", str(volume), "/System/Library/Sounds/%s.aiff" % name]
        try:
            subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        except (OSError, subprocess.SubprocessError):
            pass  # it is only a sound

    threading.Thread(target=run, daemon=True).start()


class Ear:
    """Notices what deserves a sound from one update for the meter to the next."""

    def __init__(self):
        self.before = None

    def hear(self, finished, waiting):
        """Takes the number of runs ever finished, and the id of the agent waiting for input."""
        before, self.before = self.before, (finished, waiting)
        if before is None:
            return None
        if waiting and waiting != before[1]:
            return WAITING
        return FINISHED if finished > before[0] else None
