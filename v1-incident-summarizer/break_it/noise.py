"""Fake log noise for break it #2. Shared by the script and the Streamlit UI. No heavy imports."""
import random


def noise_lines(n: int = 5000, seed: int = 1) -> list[str]:
    rng = random.Random(seed)
    return [
        f"2026-12-05T08:{i % 60:02d}:{i % 60:02d}Z app[2201]: INFO  request ok id={rng.randrange(10**6)} "
        f"path=/api/items/{rng.randrange(500)} ms={rng.randrange(20, 300)}"
        for i in range(n)
    ]


def bury(logs: str, n: int = 5000, seed: int = 1) -> str:
    """Put the real log lines in the middle of n lines of harmless noise."""
    noise = noise_lines(n, seed)
    mid = len(noise) // 2
    return "\n".join(noise[:mid] + logs.splitlines() + noise[mid:])
