"""Compare baseline and dynamic UDP concurrency with receiver packet counts."""
import json
from pathlib import Path
import socket
import struct
import subprocess
import sys
import time
import urllib.request

ROOT = Path.home() / "SDN-Campus-Network"
DEST = 13
DURATION = 12
RATE_BPS = 750_000
SIZE = 1000
PACKETS = DURATION * RATE_BPS // (SIZE * 8)
URL = "http://127.0.0.1:8080"


# Each sender paces numbered UDP datagrams. The receiver counts unique sequence numbers through a
# one-second drain window so loss is independent of iPerf3 final reports.
def endpoint(role, port, start):
    port, start = int(port), float(start)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        if role == "receive":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 262144)
            sock.bind(("", port))
            sock.settimeout(0.2)
            seen = set()
            print("ready", flush=True)
            while time.monotonic() < start + DURATION + 1:
                try:
                    data = sock.recv(65536)
                except socket.timeout:
                    continue
                if len(data) == SIZE:
                    seen.add(struct.unpack_from("!I", data)[0])
            print(json.dumps({"received": len(seen)}), flush=True)
        else:
            sent = 0
            for seq in range(PACKETS):
                time.sleep(max(0, start + seq * SIZE * 8 / RATE_BPS - time.monotonic()))
                sock.sendto(struct.pack("!I",seq).ljust(SIZE,b"x"), (f"10.0.0.{DEST}",port))
                sent += 1
            print(json.dumps({"sent": sent}), flush=True)


# Read live topology and route state, or submit a local studio control command.
def api(action=None, **kw):
    req = urllib.request.Request(
        URL + ("/api/control" if action else "/api/state"),
        data=json.dumps(dict(action=action, **kw)).encode() if action else None,
        headers={"Origin": URL, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=8) as resp:
        result = json.load(resp)
    if result.get("error"):
        raise RuntimeError(result["error"])
    return result


# Wait for the controller snapshot to confirm the selected policy before starting a trial.
def switch(policy):
    api("policy", mode=policy)
    for _ in range(60):
        if api()["controller"]["active_policy"] == policy:
            return
        time.sleep(0.2)
    raise RuntimeError("Policy confirmation timed out")


# Enter the chosen Mininet host's network namespace so the UDP packets traverse the actual
# emulated campus.
def launch(host, role, port, start):
    pid = subprocess.check_output(["pgrep", "-f", f"mininet:h{host}$"], text=True).split()[0]
    return subprocess.Popen(
        ["sudo", "-n", "mnexec", "-a", pid, "python3", "-u", __file__, "endpoint",
         role, str(port), str(start)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )


# Run simultaneous senders at the same offered rate and measure receiver payload, loss, link
# occupancy and route changes for one policy and stream count.
def trial(policy, streams, repeat):
    status = api("status")
    if status["streams"] or status["failed"]:
        raise RuntimeError("The lab must be idle with all links restored")
    # Select the opposite mode during the quiet interval so each trial
    # recalculates existing paths for the policy under test.
    switch("dynamic" if policy == "baseline" else "baseline")
    time.sleep(4)
    switch(policy)
    time.sleep(1)
    start = time.monotonic() + 4
    receivers, senders, peaks, paths = [], [], [], {}
    changes = 0
    try:
        for src in range(1, streams+1):
            proc = launch(DEST, "receive", 5950+src, start)
            receivers.append(proc)
            if proc.stdout.readline().strip() != "ready":
                raise RuntimeError("Receiver did not bind")
        for src in range(1, streams+1):
            senders.append(launch(src, "send", 5950+src, start))
        # Exclude the quiet setup interval from the window used to report busiest-link
        # utilization.
        if time.monotonic() >= start:
            raise RuntimeError("Senders did not start within synchronization window")
        while time.monotonic() < start + DURATION:
            s = api()
            for r in s["active_paths"]:
                if r["destination_ip"] != f"10.0.0.{DEST}" or r.get("dscp",0) != 0:
                    continue
                src_ip = r["source_ip"]
                if int(src_ip.split(".")[-1]) not in range(1, streams+1):
                    continue
                if src_ip in paths and paths[src_ip] != r["path"] and time.monotonic() >= start:
                    changes += 1
                paths[src_ip] = r["path"]
            if time.monotonic() >= start:
                valid = [r["measured_rate_bps"] / (r["bandwidth_mbps"] * 1e6) * 100
                         for r in s["network"]["links"] if r["operational"]
                         and not r.get("telemetry_stale") and r.get("measured_rate_bps") is not None]
                if valid:
                    peaks.append(max(valid))
            time.sleep(.75)
        sent, received = [], []
        # Use sender and receiver counts instead of counting completed control sessions. This
        # measures delivery even when congestion is severe.
        for group, key, counts in ((senders,"sent",sent),(receivers,"received",received)):
            for proc in group:
                out, err = proc.communicate(timeout=8)
                if proc.returncode:
                    raise RuntimeError(err)
                counts.append(json.loads(out)[key])
        assert all(x == PACKETS for x in sent), sent
        assert all(0 <= r <= s for r,s in zip(received,sent))
        row = dict(policy=policy,streams=streams,repeat=repeat,duration_s=DURATION,
                   rate_per_stream_kbps=RATE_BPS/1000, offered_mbps=sum(sent)*SIZE*8/DURATION/1e6,
                   received_mbps=sum(received)*SIZE*8/DURATION/1e6,
                   packet_loss_percent=(sum(sent)-sum(received))/sum(sent)*100,
                   sent=sent,received=received,route_changes_observed=changes,
                   mean_peak_percent=sum(peaks)/len(peaks) if peaks else None, paths=paths)
        print(json.dumps(row),flush=True)
        with open(ROOT/"results/udp-concurrency-comparison.jsonl","a") as f:
            print(json.dumps(row),file=f)
    finally:
        for proc in senders+receivers:
            if proc.poll() is None:
                proc.terminate()
                try: proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


# Repeat each load three times with both policies. Alternate their order and restore the initial
# policy in a finally block.
def main():
    status=api("status")
    if status["streams"] or status["failed"]:
        raise RuntimeError("The lab must be idle with all links restored")
    initial = api()["controller"]["active_policy"]
    path = ROOT/"results/udp-concurrency-comparison.jsonl"
    if path.exists():
        raise RuntimeError("Comparison result already exists")
    try:
        for repeat in range(1,4):
            for streams in (1,3,6,9):
                for policy in (("baseline","dynamic") if repeat % 2 else ("dynamic","baseline")):
                    trial(policy,streams,repeat)
    finally:
        switch(initial)
        print("Original policy restored:", initial, flush=True)


if __name__=="__main__":
    if len(sys.argv)>1:
        endpoint(*sys.argv[2:])
    else:
        main()