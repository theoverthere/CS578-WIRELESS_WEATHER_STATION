"""
Analyze packet-loss runs recorded by ble_logger.py.

    python3 benchmark/analyze.py                   # every CSV in benchmark/results/
    python3 benchmark/analyze.py results/5m*.csv   # specific files

Writes to benchmark/results/summary/:
    runs.csv        one row per run
    conditions.csv  runs grouped by condition (mean, min, max loss across reps)
    summary.md      the same as markdown tables, ready to paste into the report
    loss_by_condition.png  (if matplotlib is installed)

How loss is measured: the Pi gives every packet a sequence number (0-65535, wraps).
Expected = highest seq - lowest seq + 1 seen during the run, after unwrapping.
Lost = expected - unique packets received. Packets lost before the first received
packet or after the last one can't be detected this way, so keep runs long.
"""
import csv
import glob
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def load_run(path):
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    packets = [r for r in rows if r["event"] == "packet"]
    events = [r for r in rows if r["event"] != "packet"]
    cond = rows[0]["condition"] if rows else os.path.basename(path)
    rep = rows[0]["rep"] if rows else "?"
    return cond, rep, packets, events


def analyze_run(packets, events):
    seen, dup, ooo = set(), 0, 0
    wraps, last_raw, max_seq = 0, None, None
    arrivals = []
    for p in packets:
        raw = int(p["sequence"])
        if last_raw is not None and raw < last_raw - 32768:
            wraps += 1
        last_raw = raw
        s = raw + wraps * 65536
        if s in seen:
            dup += 1
            continue
        if max_seq is not None and s < max_seq:
            ooo += 1
        seen.add(s)
        max_seq = s if max_seq is None else max(max_seq, s)
        arrivals.append(float(p["arrival_unix"]))

    received = len(seen)
    expected = (max(seen) - min(seen) + 1) if seen else 0
    lost = expected - received
    gaps = [b - a for a, b in zip(arrivals, arrivals[1:])]
    # longest run of consecutive missing sequence numbers
    ordered = sorted(seen)
    longest_burst = max([b - a - 1 for a, b in zip(ordered, ordered[1:])], default=0)
    times = [float(e["arrival_unix"]) for e in events if e.get("arrival_unix")] + arrivals
    return {
        "received": received,
        "expected": expected,
        "lost": lost,
        "loss_pct": round(100 * lost / expected, 3) if expected else None,
        "duplicates": dup,
        "out_of_order": ooo,
        "longest_loss_burst": longest_burst,
        "mean_interval_s": round(statistics.mean(gaps), 3) if gaps else None,
        "jitter_s": round(statistics.pstdev(gaps), 3) if len(gaps) > 1 else None,
        "max_gap_s": round(max(gaps), 3) if gaps else None,
        "disconnects": sum(1 for e in events if e["event"] == "disconnected"),
        "duration_s": round(max(times) - min(times), 1) if times else 0,
    }


def write_csv(path, rows):
    if not rows:
        return
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def md_table(rows):
    if not rows:
        return "_no data_\n"
    cols = list(rows[0].keys())
    out = "| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n"
    for r in rows:
        out += "| " + " | ".join("" if r[c] is None else str(r[c]) for c in cols) + " |\n"
    return out


def main():
    files = sys.argv[1:] or sorted(glob.glob(os.path.join(HERE, "results", "*.csv")))
    if not files:
        sys.exit("No CSV files found. Record runs with ble_logger.py first.")
    out_dir = os.path.join(HERE, "results", "summary")
    os.makedirs(out_dir, exist_ok=True)

    runs = []
    for path in files:
        cond, rep, packets, events = load_run(path)
        runs.append({"condition": cond, "rep": rep, "file": os.path.basename(path), **analyze_run(packets, events)})

    groups = {}
    for r in runs:
        if r["loss_pct"] is not None:
            groups.setdefault(r["condition"], []).append(r)
    conditions = []
    for cond, rs in groups.items():
        losses = [r["loss_pct"] for r in rs]
        conditions.append({
            "condition": cond,
            "runs": len(rs),
            "packets_expected": sum(r["expected"] for r in rs),
            "mean_loss_pct": round(statistics.mean(losses), 3),
            "min_loss_pct": min(losses),
            "max_loss_pct": max(losses),
            "longest_burst": max(r["longest_loss_burst"] for r in rs),
            "disconnects": sum(r["disconnects"] for r in rs),
        })

    write_csv(os.path.join(out_dir, "runs.csv"), runs)
    write_csv(os.path.join(out_dir, "conditions.csv"), conditions)
    with open(os.path.join(out_dir, "summary.md"), "w") as f:
        f.write("## Packet loss by condition\n\n" + md_table(conditions))
        f.write("\n## Individual runs\n\n" + md_table([{k: v for k, v in r.items() if k != "file"} for r in runs]))

    print(md_table(conditions))
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        names = [c["condition"] for c in conditions]
        means = [c["mean_loss_pct"] for c in conditions]
        err = [[m - c["min_loss_pct"] for m, c in zip(means, conditions)],
               [c["max_loss_pct"] - m for m, c in zip(means, conditions)]]
        fig, ax = plt.subplots(figsize=(max(5, 1.2 * len(names) + 2), 4))
        ax.bar(names, means, yerr=err, capsize=4, color="#2563eb")
        ax.set_ylabel("Packet loss (%)")
        ax.set_title("BLE packet loss by condition (bars: mean, whiskers: min-max)")
        ax.set_ylim(bottom=0)
        ax.spines[["top", "right"]].set_visible(False)
        plt.xticks(rotation=20, ha="right")
        fig.tight_layout()
        fig.savefig(os.path.join(out_dir, "loss_by_condition.png"), dpi=150)
    except ImportError:
        print("(matplotlib not installed: skipped the chart)")
    print(f"Wrote results to {out_dir}")


if __name__ == "__main__":
    main()
