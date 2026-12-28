import argparse
from concurrent.futures import ThreadPoolExecutor
import math
import os
from pathlib import Path
from statistics import median, quantiles
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
NOISE = 0.02

def gather_programs():
    programs = {}
    for source in sorted((ROOT / "benchmarks" / "programs").glob("*.sbpl")):
        summary = source.read_text().split("\n", 1)[0].lstrip("; ")
        programs[source.stem] = (summary, source, [])

    pi = ROOT / "examples" / "pi.sbpl"
    programs["pi"] = ("decimal arithmetic", pi, ["1000"])
    programs["compiler"] = ("sbpl itself, interpreting pi",
                            ROOT / "src" / "sbpl.sbpl", ["-s", "--interpret", pi, "--", "60"])
    return programs


def build(compiler, source, output):
    result = subprocess.run([compiler, "-s", "-o", output, source], capture_output=True, text=True)
    return result.stderr.strip() or "compiler failed" if result.returncode else None


def run(binary, args):
    start = time.perf_counter()
    result = subprocess.run([binary, *args], capture_output=True)
    return time.perf_counter() - start, (result.returncode, result.stdout)


def measure(binaries, args, rounds):
    times = [], []
    outputs = set()

    for i in range(rounds + 1):
        for side in (0, 1) if i % 2 else (1, 0):
            elapsed, output = run(binaries[side], args)
            outputs.add(output)
            if i:
                times[side].append(elapsed)

    return times, len(outputs) == 1 and not next(iter(outputs))[0]


def is_noise(old, new):
    if abs(median(old) / median(new) - 1) < NOISE:
        return True
    if len(old) < 2:
        return False

    low, _, high = quantiles([a / b for a, b in zip(old, new)], n=4)
    return low <= 1 <= high


def main():
    programs = gather_programs()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old", type=Path, help="compiler to use as the baseline")
    parser.add_argument("new", type=Path, help="compiler to compare with it")
    parser.add_argument("names", nargs="*", metavar="name", help=f"any of: {', '.join(programs)}")
    parser.add_argument("-n", "--rounds", type=int, default=9, help="timed runs of each program (default: 9)")
    options = parser.parse_args()

    if options.rounds < 1:
        parser.error("--rounds must be at least 1")

    for compiler in options.old, options.new:
        if not os.access(compiler, os.X_OK) or compiler.is_dir():
            parser.error(f"not an executable: {compiler}")

    for name in options.names:
        if name not in programs:
            parser.error(f"unknown benchmark: {name}")

    names = options.names or list(programs)
    compilers = options.old.resolve(), options.new.resolve()
    terminal = sys.stdout.isatty()
    colour = terminal and "NO_COLOR" not in os.environ

    def paint(code, text):
        return f"\033[{code}m{text}\033[0m" if colour else text

    def status(text):
        if terminal:
            print(f"\r\033[K{text}", end="", flush=True)

    print(f"\n  old:  {options.old}\n  new:  {options.new}\n")

    if compilers[0].read_bytes() == compilers[1].read_bytes():
        print("  note: Identical compilers\n")

    summary_width = max(len(programs[name][0]) for name in names)
    header = f"  {'benchmark':<11} {'summary':<{summary_width}} {'old':>9} {'new':>9} {'speedup':>8}"
    print(paint(1, header))

    speedups = []
    failures = []

    with tempfile.TemporaryDirectory(prefix="sbpl-bench-") as folder:
        folder = Path(folder)
        (folder / "std").symlink_to(ROOT / "std", target_is_directory=True)

        status("  compiling...")
        jobs = {(name, side): (compilers[side], programs[name][1], folder / f"{name}-{side}")
                for name in names for side in (0, 1)}

        with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
            errors = dict(zip(jobs, pool.map(lambda job: build(*job), jobs.values())))

        for name in names:
            summary, _, args = programs[name]
            label = f"  {name:<11} {summary:<{summary_width}}"
            status(f"{label} running...")
            broken = [f"{('old', 'new')[side]} compiler: {errors[name, side]}" for side in (0, 1) if errors[name, side]]
            times = []

            if not broken:
                times, valid = measure([folder / f"{name}-{side}" for side in (0, 1)], args, options.rounds)
                if not valid:
                    broken = ["the programs failed or their output differs"]

            status("")
            if broken:
                failures += [f"{name}: {reason}" for reason in broken]
                print(f"{label} {paint(31, 'failed')}")
                continue

            old, new = map(median, times)
            speedup = old / new
            speedups.append(speedup)

            style = 2 if is_noise(*times) else 32 if speedup > 1 else 31
            print(f"{label} {old * 1e3:>6.1f} ms {new * 1e3:>6.1f} ms "
                  + paint(style, f"{speedup:>7.2f}x{'  ~ noise' if style == 2 else ''}"))

    if speedups:
        mean = math.exp(sum(map(math.log, speedups)) / len(speedups))
        print(paint(1, f"\n  {'geometric mean':<{summary_width + 32}} {mean:>7.2f}x\n"))

    for failure in failures:
        print(f"  {failure}")

    return bool(failures)

if __name__ == "__main__":
    sys.exit(main())
