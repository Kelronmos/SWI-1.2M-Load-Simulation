#!/usr/bin/env python3
import os, sys, json, time, hashlib, zipfile, csv, platform
import resource, shutil, subprocess, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
EVIDENCE = ROOT / "evidence"
REPORTS.mkdir(exist_ok=True)
EVIDENCE.mkdir(exist_ok=True)

TOTAL = 1_200_000
BATCH = 10_000
RESERVE = 512 * 1024 * 1024

def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def memory():
    result = {}
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith(("VmRSS:", "VmHWM:", "VmSize:")):
                    k, v = line.split(":", 1)
                    result[k] = v.strip()
    except Exception:
        pass
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith(("MemTotal:", "MemAvailable:", "MemFree:")):
                    k, v = line.split(":", 1)
                    result[k] = v.strip()
    except Exception:
        pass
    return result

def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024*1024), b""):
            h.update(block)
    return h.hexdigest()

def main():
    stamp = datetime.datetime.now().strftime("%Y%m%dT%H%M%S")
    data = EVIDENCE / f"synthetic_1p2m_{stamp}.jsonl"
    report = REPORTS / f"SWI_1P2M_REPORT_{stamp}.json"
    csvfile = REPORTS / f"SWI_1P2M_CHECKPOINTS_{stamp}.csv"

    free = shutil.disk_usage(ROOT).free
    if free < RESERVE + 250*1024*1024:
        print("BLOCKED: insufficient free storage for safe run.")
        print("Free bytes:", free)
        sys.exit(2)

    checkpoints = {10_000, 100_000, 300_000, 600_000, 1_200_000}
    completed = failed = 0
    start = time.perf_counter()
    cpu_start = time.process_time()
    mem_start = memory()
    rows = []
    chain = hashlib.sha256(b"SWI-1.2M-SYNTHETIC-START").digest()
    last_checkpoint = start

    print("SWI 1.2M SYNTHETIC LOAD TEST")
    print("Target:", TOTAL)
    print("Batch:", BATCH)
    print("Free storage before:", free)
    print("Starting...")

    with open(data, "w", buffering=1024*1024) as out:
        while completed < TOTAL:
            n = min(BATCH, TOTAL - completed)
            for _ in range(n):
                i = completed + 1
                # Synthetic, non-personal test record.
                record = {
                    "record_id": i,
                    "cohort": (i % 3000) + 1,
                    "score": i % 101,
                    "status": "SIMULATED"
                }
                raw = json.dumps(record, separators=(",", ":")).encode()
                chain = hashlib.sha256(chain + raw).digest()
                record["integrity"] = chain.hex()
                out.write(json.dumps(record, separators=(",", ":")) + "\n")
                completed += 1

            if completed in checkpoints:
                t = time.perf_counter()
                elapsed = t - start
                sample = {
                    "records": completed,
                    "elapsed_seconds": round(elapsed, 4),
                    "average_records_per_second": round(completed / elapsed, 2),
                    "interval_seconds": round(t - last_checkpoint, 4),
                    "memory": memory(),
                    "free_storage_bytes": shutil.disk_usage(ROOT).free
                }
                rows.append(sample)
                print(json.dumps(sample))
                last_checkpoint = t

    elapsed = time.perf_counter() - start
    cpu_elapsed = time.process_time() - cpu_start
    size = data.stat().st_size
    digest = sha_file(data)
    free_after = shutil.disk_usage(ROOT).free

    # Independent count and integrity-chain replay.
    checked = 0
    replay = hashlib.sha256(b"SWI-1.2M-SYNTHETIC-START").digest()
    integrity_ok = True
    with open(data) as f:
        for line in f:
            r = json.loads(line)
            supplied = r.pop("integrity")
            raw = json.dumps(r, separators=(",", ":")).encode()
            replay = hashlib.sha256(replay + raw).digest()
            if replay.hex() != supplied:
                integrity_ok = False
                failed += 1
            checked += 1

    result = {
        "test": "SWI_1P2M_SYNTHETIC_LOAD",
        "timestamp_utc": now(),
        "device": platform.platform(),
        "python": sys.version,
        "requested_records": TOTAL,
        "completed_records": completed,
        "independently_checked_records": checked,
        "failed_records": failed,
        "not_started": TOTAL - completed,
        "elapsed_seconds": round(elapsed, 4),
        "records_per_second": round(completed / elapsed, 2),
        "cpu_process_seconds": round(cpu_elapsed, 4),
        "cpu_seconds_per_wall_second": round(cpu_elapsed / elapsed, 4),
        "memory_before": mem_start,
        "memory_after": memory(),
        "checkpoints": rows,
        "dataset_bytes": size,
        "dataset_sha256": digest,
        "integrity_chain_verified": integrity_ok,
        "free_storage_before_bytes": free,
        "free_storage_after_bytes": free_after,
        "storage_consumed_bytes": free - free_after,
        "dataset": str(data),
        "status": "PASS" if completed == TOTAL and checked == TOTAL and failed == 0 and integrity_ok else "FAIL",
        "classification": "SYNTHETIC_WORKLOAD_ONLY",
        "PROVEN": "NO",
        "SEALED": "NO",
        "PRODUCTION_AUTHORIZED": "NO"
    }

    report.write_text(json.dumps(result, indent=2))
    with open(csvfile, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=[
            "records", "elapsed_seconds",
            "average_records_per_second", "interval_seconds",
            "free_storage_bytes"
        ])
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k) for k in w.fieldnames})

    print("\nFINAL RESULT")
    print(json.dumps(result, indent=2))

    # Export report, checkpoints, dataset and reproducibility protocol.
    export = ROOT / f"SWI_1P2M_EVIDENCE_{stamp}.zip"
    with zipfile.ZipFile(export, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.write(data, "dataset/" + data.name)
        z.write(report, "reports/" + report.name)
        z.write(csvfile, "reports/" + csvfile.name)
        z.write(ROOT / "docs/TEST_PROTOCOL.md", "TEST_PROTOCOL.md")

    print("\nEXPORT:", export)
    print("EXPORT_BYTES:", export.stat().st_size)
    print("EXPORT_SHA256:", sha_file(export))
    print("STATUS:", result["status"])

if __name__ == "__main__":
    main()
