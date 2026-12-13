# -*- coding: utf-8 -*-
"""Contadores, victorias/derrotas y relojes. Todo protegido por un único candado."""
import threading
import time


class Clock:
    """Cronómetro pausable."""

    def __init__(self, now=time.monotonic):
        self.now, self.total, self.since = now, 0.0, None

    def start(self):
        if self.since is None:
            self.since = self.now()

    def pause(self):
        if self.since is not None:
            self.total += self.now() - self.since
            self.since = None

    def reset(self):
        running = self.since is not None
        self.total, self.since = 0.0, None
        if running:
            self.start()

    def elapsed(self):
        return self.total + (self.now() - self.since if self.since is not None else 0.0)


class Stats:
    def __init__(self, config, now=time.monotonic):
        self.config = config
        self.lock = threading.RLock()
        self.session = Clock(now)
        self.run = Clock(now)
        self.run_open = False        # hay una partida en curso
        self.run_recorded = False    # ya se anotó su resultado
        self.session_games = 0

    def begin_run(self):
        with self.lock:
            self.run_open, self.run_recorded = True, False
            self.run.reset()
            self.run.start()
            self.session_games += 1
            self._add("games", 1)

    def abandon_run(self):
        with self.lock:
            self.run_open = False
            self.run_recorded = False
            self.run.pause()
            self.run.reset()

    def record_result(self, outcome):
        """Anota una sola vez el resultado de la partida en curso. Devuelve la duración o None."""
        with self.lock:
            if outcome not in ("win", "loss") or not self.run_open or self.run_recorded:
                return None
            self.run_recorded = True
            duration = self.run.elapsed()
            self.run.pause()
            with self.config.lock:
                data = self.config.data
                data["wins" if outcome == "win" else "losses"] += 1
                data["run_times"] = (data["run_times"] + [{"seconds": round(duration, 1), "outcome": outcome}])[-60:]
            self.config.save()
            return duration

    def add(self, key, amount=1):
        with self.lock:
            self._add(key, amount)

    def _add(self, key, amount):
        with self.config.lock:
            self.config.data["stats"][key] = max(0, self.config.data["stats"].get(key, 0) + amount)
        self.config.save()

    def reset(self):
        with self.lock:
            with self.config.lock:
                data = self.config.data
                data["stats"] = {key: 0 for key in data["stats"]}
                data["wins"] = data["losses"] = 0
                data["run_times"] = []
            self.session.reset()
            self.session_games = 0
            self.run_open = False
            self.run_recorded = False
            self.run.pause()
            self.run.reset()
            self.config.save()

    def snapshot(self):
        with self.lock, self.config.lock:
            data = self.config.data
            seconds = self.session.elapsed()
            total = data["wins"] + data["losses"]
            return {
                "counters": dict(data["stats"]),
                "wins": data["wins"], "losses": data["losses"],
                "win_rate": data["wins"] * 100.0 / total if total else None,
                "runs": list(data["run_times"]),
                "session_seconds": seconds,
                "run_seconds": self.run.elapsed() if self.run_open else 0.0,
                "session_games": self.session_games,
                # Con menos de un minuto la extrapolación por hora no significa nada.
                "games_per_hour": self.session_games * 3600.0 / seconds if seconds >= 60 else None,
            }
