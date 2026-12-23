"""Estimates when a limit will run out, from how fast it has been filling up.

Looks back over the last fifth of the limit's window: one hour of a 5-hour limit, or about
a day and a half of a weekly one, which is long enough to include a night. Until there is
that much to go on, it uses the average since the window began.
"""

import json

from companion import write_json

LOOKBACK = 0.2  # share of the window to look back over
ENOUGH = 0.6  # share of the look-back that must be covered before it is trusted
TOO_EARLY = 0.1  # share of the window that must have passed before its average means much
MARGIN = 0.02  # how clearly it must run out before the reset, as a share of the window
TOO_OLD = 2 * 3600  # seconds after which numbers say nothing about the present


def run_out(samples, used, resets, length, now):
    """Unix time at which usage reaches 100 at the present pace, or None if unknowable.

    `samples` are earlier (time, used) pairs from the same window, oldest first.
    """
    if not resets or not length or not 0 < used < 100:
        return None
    look = LOOKBACK * length
    pace = None
    # Measure from the last sample before the look-back, or failing that the first one in it.
    before = [s for s in samples if s[0] <= now - look]
    then, used_then = before[-1] if before else samples[0] if samples else (now, used)
    if now - then >= ENOUGH * look:
        pace = (used - used_then) / (now - then)
    else:
        passed = now - (resets - length)
        if passed >= TOO_EARLY * length:
            pace = used / passed
    if not pace or pace <= 0:
        return None
    return now + (100 - used) / pace


class Pace:
    def __init__(self, path=None):
        self.path = path
        self.windows = {}  # "Claude/WEEK" -> {resets, samples}
        self.warned = set()  # windows with a warning showing
        if path:
            try:
                with open(path) as f:
                    saved = json.load(f)
                self.windows = {
                    str(k): {"resets": int(v["resets"]), "samples": [(float(t), float(u)) for t, u in v["samples"]]}
                    for k, v in saved.items()
                }
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                pass  # only estimates depend on it; start again

    def annotate(self, providers, now):
        """Adds "o", the time a limit will run out, to windows that will not last."""
        changed = False
        for prov in providers:
            for w in prov.get("w") or []:
                key = "%s/%s" % (prov["n"], w["l"])
                length, resets, used = w["d"] * 60, w["r"], w["u"]
                old = self.windows.get(key)
                # Reported reset times wobble by a second or two within one window.
                if old and (abs(old["resets"] - resets) > MARGIN * length or used < old["samples"][-1][1] - 1):
                    old = None
                if not resets or not length:
                    self.warned.discard(key)
                    continue
                if old is None:
                    old = self.windows[key] = {"resets": resets, "samples": [(prov["ts"], used)]}
                    self.warned.discard(key)
                    changed = True
                samples = old["samples"]
                if prov["ts"] - samples[-1][0] >= length / 300:
                    samples.append((prov["ts"], used))
                    # Only one sample from before the look-back is needed.
                    while len(samples) > 2 and samples[1][0] < now - LOOKBACK * length:
                        samples.pop(0)
                    changed = True
                out = run_out(samples, used, resets, length, now) if now - prov["ts"] < TOO_OLD else None
                # Once shown, a warning stays until things are clearly fine again.
                slack = MARGIN * length if key in self.warned else -MARGIN * length
                if out is not None and out < resets + slack:
                    self.warned.add(key)
                    # To the nearest ten minutes, so that it holds still from one update to the next.
                    w["o"] = int(round(min(out, resets) / 600) * 600)
                else:
                    self.warned.discard(key)
        if changed and self.path:
            try:
                write_json(self.path, self.windows)
            except OSError:
                pass  # such as a full disk; it only matters after a restart
        return providers
