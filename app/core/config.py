"""Limites explícitos do MVP em memória; ajustar após medir o uso."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    stale_after_s: float = 5.0
    max_runs: int = 32
    max_alerts_per_run: int = 1000
