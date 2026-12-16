# Practical 4: Server Log Analyzer
from collections import Counter, defaultdict, deque
import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import tempfile

# Regex for standard Common/Combined web server log lines:
# <ip> <ident> <user> [<timestamp>] "<method> <page> <protocol>" <status> <size>
LOG_PATTERN = re.compile(
    r'^(?P<ip>(?:\d{1,3}\.){3}\d{1,3})\s+'
    r'\S+\s+\S+\s+'
    r'\[(?P<timestamp>[^\]]+)\]\s+'
    r'"(?P<method>[A-Z]+)\s+(?P<page>[^"\s]+)(?:\s+[^"]+)?"\s+'
    r'(?P<status>\d{3})\s+'
    r'(?P<size>\d+|-)'
    r'(?:\s+"[^"]*"\s+"[^"]*")?\s*$'
)

FAILED_LOGIN_STATUS = 401
FAILURE_WINDOW = timedelta(seconds=60)
FAILURE_THRESHOLD = 5


def parse_timestamp(raw_timestamp):
    """Parse log timestamps into naive UTC-aligned datetimes for safe comparison."""
    for fmt in ("%d/%b/%Y:%H:%M:%S %z", "%d/%b/%Y:%H:%M:%S"):
        try:
            dt = datetime.strptime(raw_timestamp, fmt)
            if dt.tzinfo is not None:
                dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
            return dt
        except ValueError:
            continue
    return None


def is_valid_ipv4(ip):
    parts = ip.split(".")
    return len(parts) == 4 and all(0 <= int(part) <= 255 for part in parts)


def parse_log_line(line):
    """Extract fields from one log line; return None if the line is broken."""
    match = LOG_PATTERN.match(line.rstrip("\r\n"))
    if not match:
        return None

    ip = match.group("ip")
    if not is_valid_ipv4(ip):
        return None

    timestamp = parse_timestamp(match.group("timestamp"))
    if timestamp is None:
        return None

    return {
        "ip": ip,
        "timestamp": timestamp,
        "timestamp_str": match.group("timestamp"),
        "method": match.group("method"),
        "page": match.group("page"),
        "status": int(match.group("status")),
    }


def create_sample_log(filepath):
    """Create a realistic sample web server log file in chronological order."""
    sample_lines = [
        # Normal traffic across 12 distinct IPs (to test Top 10 IPs) and multiple pages
        '10.0.0.1 - - [16/Dec/2026:10:00:01 +0530] "GET /index.html HTTP/1.1" 200 1024',
        '10.0.0.2 - - [16/Dec/2026:10:00:02 +0530] "GET /about HTTP/1.1" 200 512',
        '10.0.0.1 - - [16/Dec/2026:10:00:03 +0530] "GET /products HTTP/1.1" 200 2048',
        '10.0.0.3 - - [16/Dec/2026:10:00:04 +0530] "GET /index.html HTTP/1.1" 200 1024',
        '10.0.0.4 - - [16/Dec/2026:10:00:05 +0530] "GET /missing-page HTTP/1.1" 404 256',
        '10.0.0.5 - - [16/Dec/2026:10:00:06 +0530] "POST /login HTTP/1.1" 401 128',
        '10.0.0.6 - - [16/Dec/2026:10:00:07 +0530] "GET /contact HTTP/1.1" 200 640',
        '10.0.0.7 - - [16/Dec/2026:10:00:08 +0530] "GET /index.html HTTP/1.1" 200 1024',
        '10.0.0.8 - - [16/Dec/2026:10:00:09 +0530] "GET /pricing HTTP/1.1" 301 0',
        '10.0.0.9 - - [16/Dec/2026:10:00:10 +0530] "GET /api/data HTTP/1.1" 500 310',
        '10.0.0.10 - - [16/Dec/2026:10:00:11 +0530] "GET /index.html HTTP/1.1" 200 1024',
        '10.0.0.11 - - [16/Dec/2026:10:00:12 +0530] "GET /products HTTP/1.1" 200 2048',
        # Broken lines that should be skipped and counted
        'CORRUPTED LINE WITHOUT VALID FORMAT',
        '10.0.0.12 - - [99/Dec/2026:10:00:13 +0530] "GET /index.html HTTP/1.1" 200 1024',
        '999.999.1.1 - - [16/Dec/2026:10:00:14 +0530] "GET /index.html HTTP/1.1" 200 1024',
        # 5 failed logins in 40s from 10.0.0.20 (should NOT be flagged: rule is > 5)
        '10.0.0.20 - - [16/Dec/2026:10:01:00 +0530] "POST /login HTTP/1.1" 401 128',
        '10.0.0.20 - - [16/Dec/2026:10:01:10 +0530] "POST /login HTTP/1.1" 401 128',
        '10.0.0.20 - - [16/Dec/2026:10:01:20 +0530] "POST /login HTTP/1.1" 401 128',
        '10.0.0.20 - - [16/Dec/2026:10:01:30 +0530] "POST /login HTTP/1.1" 401 128',
        '10.0.0.20 - - [16/Dec/2026:10:01:40 +0530] "POST /login HTTP/1.1" 401 128',
        # 6 failed logins in 40s from 192.168.1.50 (MUST be flagged)
        '192.168.1.50 - - [16/Dec/2026:10:02:00 +0530] "POST /login HTTP/1.1" 401 128',
        '192.168.1.50 - - [16/Dec/2026:10:02:08 +0530] "POST /login HTTP/1.1" 401 128',
        '192.168.1.50 - - [16/Dec/2026:10:02:16 +0530] "POST /login HTTP/1.1" 401 128',
        '192.168.1.50 - - [16/Dec/2026:10:02:24 +0530] "POST /login HTTP/1.1" 401 128',
        '192.168.1.50 - - [16/Dec/2026:10:02:32 +0530] "POST /login HTTP/1.1" 401 128',
        '192.168.1.50 - - [16/Dec/2026:10:02:40 +0530] "POST /login HTTP/1.1" 401 128',
        # Additional normal traffic so Top 10 IPs and most requested pages are clear
        '10.0.0.1 - - [16/Dec/2026:10:03:00 +0530] "GET /dashboard HTTP/1.1" 200 4096',
        '10.0.0.2 - - [16/Dec/2026:10:03:05 +0530] "GET /index.html HTTP/1.1" 200 1024',
        '10.0.0.3 - - [16/Dec/2026:10:03:10 +0530] "GET /products HTTP/1.1" 200 2048',
        '10.0.0.1 - - [16/Dec/2026:10:03:15 +0530] "GET /index.html HTTP/1.1" 200 1024',
    ]

    path = Path(filepath)
    with path.open("w", encoding="utf-8") as log_file:
        for line in sample_lines:
            log_file.write(line + "\n")
    return path


def analyze_log(
    filepath,
    failure_window=FAILURE_WINDOW,
    failure_threshold=FAILURE_THRESHOLD,
):
    """Stream a log file line by line and compute counts and flagged IPs."""
    status_counts = Counter()
    ip_counts = Counter()
    page_counts = Counter()
    failure_times = defaultdict(deque)
    flagged_ips = {}

    total_lines = 0
    valid_lines = 0
    broken_lines = 0

    with Path(filepath).open("r", encoding="utf-8", errors="replace") as log_file:
        for line in log_file:
            total_lines += 1
            entry = parse_log_line(line)
            if entry is None:
                broken_lines += 1
                continue

            valid_lines += 1
            ip = entry["ip"]
            status = entry["status"]
            page = entry["page"]
            timestamp = entry["timestamp"]

            status_counts[status] += 1
            ip_counts[ip] += 1
            page_counts[page] += 1

            if status == FAILED_LOGIN_STATUS:
                dq = failure_times[ip]
                dq.append((timestamp, entry["timestamp_str"]))
                while dq and (timestamp - dq[0][0]) > failure_window:
                    dq.popleft()

                if len(dq) > failure_threshold:
                    if ip not in flagged_ips:
                        flagged_ips[ip] = {
                            "ip": ip,
                            "max_failures_in_window": len(dq),
                            "first_flagged_at": entry["timestamp_str"],
                            "window_start": dq[0][1],
                        }
                    elif len(dq) > flagged_ips[ip]["max_failures_in_window"]:
                        flagged_ips[ip]["max_failures_in_window"] = len(dq)

    return {
        "total_lines": total_lines,
        "valid_lines": valid_lines,
        "broken_lines": broken_lines,
        "status_counts": status_counts,
        "top_ips": ip_counts.most_common(10),
        "most_requested_pages": page_counts.most_common(10),
        "flagged_ips": flagged_ips,
    }


def export_csv_report(report, csv_path):
    """Write the log analysis report to a structured CSV file."""
    path = Path(csv_path)
    with path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(["Category", "Item", "Count", "Details"])

        writer.writerow(["Summary", "Total Lines", report["total_lines"], ""])
        writer.writerow(["Summary", "Valid Requests", report["valid_lines"], ""])
        writer.writerow(["Summary", "Broken Lines", report["broken_lines"], ""])

        for status, count in sorted(report["status_counts"].items()):
            writer.writerow(["Status Code", status, count, ""])

        for rank, (ip, count) in enumerate(report["top_ips"], start=1):
            writer.writerow(["Top IP", ip, count, f"Rank {rank}"])

        for rank, (page, count) in enumerate(report["most_requested_pages"], start=1):
            writer.writerow(["Most Requested Page", page, count, f"Rank {rank}"])

        for ip, info in report["flagged_ips"].items():
            details = (
                f"First flagged at {info['first_flagged_at']} "
                f"(window start {info['window_start']})"
            )
            writer.writerow(
                ["Flagged IP", ip, info["max_failures_in_window"], details]
            )

    return path


def print_report(report):
    """Print a human-readable summary of the log analysis."""
    print("===== SERVER LOG ANALYSIS REPORT =====")
    print(f"Total lines   : {report['total_lines']}")
    print(f"Valid lines   : {report['valid_lines']}")
    print(f"Broken lines  : {report['broken_lines']}")

    print("\n--- Requests by Status Code ---")
    for status, count in sorted(report["status_counts"].items()):
        print(f"  {status}: {count}")

    print("\n--- Top 10 IP Addresses ---")
    for rank, (ip, count) in enumerate(report["top_ips"], start=1):
        print(f"  {rank}. {ip} ({count} requests)")

    print("\n--- Most Requested Pages ---")
    for rank, (page, count) in enumerate(report["most_requested_pages"], start=1):
        print(f"  {rank}. {page} ({count} requests)")

    print("\n--- Flagged IPs (> 5 failed logins in 1 minute) ---")
    if not report["flagged_ips"]:
        print("  None")
    else:
        for ip, info in report["flagged_ips"].items():
            print(
                f"  {ip}: {info['max_failures_in_window']} failures within 60s "
                f"(flagged at {info['first_flagged_at']})"
            )


def run_tests():
    """Verify sliding time window, broken line skipping, counting, and CSV export."""
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)

        # Test 1: Sample log test case (6 failures in 40s must be flagged; 5 in 40s must not)
        log_path = create_sample_log(tmp / "sample_server.log")
        report = analyze_log(log_path)

        assert report["broken_lines"] == 3, f"Expected 3 broken lines, got {report['broken_lines']}"
        assert "192.168.1.50" in report["flagged_ips"], "6 failures in 40s must be flagged"
        assert report["flagged_ips"]["192.168.1.50"]["max_failures_in_window"] == 6
        assert "10.0.0.20" not in report["flagged_ips"], "5 failures in 40s must not be flagged"
        assert len(report["top_ips"]) == 10, "Top 10 IPs should return at most 10 entries"
        assert report["most_requested_pages"][0] == ("/login", 12)
        assert report["most_requested_pages"][1] == ("/index.html", 6)

        csv_path = export_csv_report(report, tmp / "report.csv")
        with csv_path.open("r", encoding="utf-8") as f:
            rows = list(csv.reader(f))
        assert rows[0] == ["Category", "Item", "Count", "Details"]
        assert any(r[0] == "Flagged IP" and r[1] == "192.168.1.50" for r in rows)

        # Test 2: 6 failures spread over > 60 seconds (at most 3 in any 60s window) -> NOT flagged
        spread_log = tmp / "spread.log"
        spread_lines = [
            '172.16.0.5 - - [16/Dec/2026:12:00:00 +0000] "POST /login HTTP/1.1" 401 100',
            '172.16.0.5 - - [16/Dec/2026:12:00:10 +0000] "POST /login HTTP/1.1" 401 100',
            '172.16.0.5 - - [16/Dec/2026:12:00:20 +0000] "POST /login HTTP/1.1" 401 100',
            '172.16.0.5 - - [16/Dec/2026:12:01:05 +0000] "POST /login HTTP/1.1" 401 100',
            '172.16.0.5 - - [16/Dec/2026:12:01:15 +0000] "POST /login HTTP/1.1" 401 100',
            '172.16.0.5 - - [16/Dec/2026:12:01:25 +0000] "POST /login HTTP/1.1" 401 100',
        ]
        spread_log.write_text("\n".join(spread_lines) + "\n", encoding="utf-8")
        spread_report = analyze_log(spread_log)
        assert "172.16.0.5" not in spread_report["flagged_ips"]

        # Test 3: 6 failures in exactly 40 seconds on an isolated log -> FLAGGED
        burst_log = tmp / "burst.log"
        burst_lines = [
            f'203.0.113.9 - - [16/Dec/2026:14:00:{sec:02d} +0000] "POST /login HTTP/1.1" 401 100'
            for sec in (0, 8, 16, 24, 32, 40)
        ]
        burst_log.write_text("\n".join(burst_lines) + "\n", encoding="utf-8")
        burst_report = analyze_log(burst_log)
        assert "203.0.113.9" in burst_report["flagged_ips"]
        assert burst_report["flagged_ips"]["203.0.113.9"]["max_failures_in_window"] == 6

    print("All tests passed!")


def main():
    base_dir = Path(__file__).resolve().parent
    log_path = create_sample_log(base_dir / "sample_server.log")
    report = analyze_log(log_path)
    print_report(report)
    csv_path = export_csv_report(report, base_dir / "server_log_report.csv")
    print(f"\nCSV report exported to: {csv_path}")


if __name__ == "__main__":
    run_tests()
    main()
