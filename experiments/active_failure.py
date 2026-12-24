"""Continuous sequenced UDP across a real Mininet link outage."""
import json
import os
import socket
import struct
import sys
import time
from pathlib import Path

PORT = 5508
SIZE = 1000
CLOCK = time.monotonic


# The sender embeds sequence numbers and monotonic send timestamps in paced UDP datagrams.
# Receiver arrivals reveal missing packets and the interruption around a link cut.
def endpoint(target):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        if target == "receive":
            sock.bind(("", PORT))
            sock.settimeout(0.5)
            print("ready", flush=True)
            end = CLOCK() + 19
            while CLOCK() < end:
                try:
                    data = sock.recv(SIZE)
                except socket.timeout:
                    continue
                seq, sent = struct.unpack_from("!Id", data)
                print(seq, sent, CLOCK(), flush=True)
        else:
            start = CLOCK()
            for seq in range(600):
                time.sleep(max(0, start + seq * 0.025 - CLOCK()))
                data = struct.pack("!Id", seq, CLOCK()).ljust(SIZE, b"x")
                sock.sendto(data, (target, PORT))


# Validate the initial path, interrupt its active first hop while sending, then record the new
# route and receiver-side evidence.
def run():
    from experiments.phase4_validation import wait_for, route
    from topology.config_loader import load_yaml
    from topology.network_builder import build_network
    policy = os.environ["CAMPUS_POLICY"]
    runtime = Path("results/runtime-state.json")
    out = Path(f"results/active-failure-{policy}.json")
    network = build_network(load_yaml("configs/campus_network.yaml"))
    children = []
    report = dict(policy=policy, passed=False)
    try:
        network.start()
        wait_for(runtime, lambda s: s.get("network", {}).get("counts", {}).get("discovered_directed_links") == 26
                 and s["controller"]["active_policy"] == policy, 60, "discovery")
        src, dst = network.get("h1", "h13")
        src.cmd("ping -c 3 -W 2 " + dst.IP())
        # Read the probe's current forward path from the controller snapshot.
        def path(s):
            return (route(s, src.IP(), dst.IP()) or {}).get("path")
        initial = path(wait_for(runtime, path, 12, "route"))
        with out.with_suffix(".txt").open("w") as log:
            # Run the sender or receiver inside its Mininet host namespace so its packets use the
            # emulated links.
            def launch(host, arg):
                child = host.popen(["python3", "-m", "experiments.active_failure", arg],
                                   mncmd=["mnexec", "-a", str(host.pid)], stdout=log)
                children.append(child)
                return child
            receiver = launch(dst, "receive")
            wait_for(runtime, lambda _: out.with_suffix(".txt").stat().st_size > 0, 4, "receiver")
            sender = launch(src, dst.IP())
            time.sleep(5)
            assert sender.poll() is None and receiver.poll() is None
            a, b = [f"s{i}" for i in initial[:2]]
            down = CLOCK()
            network.configLinkStatus(a, b, "down")
            new = path(wait_for(runtime, lambda s: path(s) and path(s) != initial
                       and list(path(s))[:2] != initial[:2], 10, "replacement"))
            observed = CLOCK()
            sender.wait(timeout=18)
            receiver.wait(timeout=10)
            network.configLinkStatus(a, b, "up")
        packets = {}
        for line in out.with_suffix(".txt").read_text().splitlines()[1:]:
            seq, sent, received = line.split()
            packets.setdefault(int(seq), (float(sent), float(received)))
        before = [r for t,r in packets.values() if r < down]
        after = [r for t,r in packets.values() if t >= down]
        report.update(initial_path=initial, replacement_path=new, failed_link=[a,b],
                      sent=600, received=len(packets), loss_percent=(600-len(packets))/6,
                      controller_observed_seconds=observed-down, failure_monotonic=down,
                      first_new_packet_seconds=min(after)-down,
                      arrival_gap_seconds=min(after)-max(before),
                      payload_bytes=SIZE, interval_ms=25,
                      received_bps_by_second=[sum(i <= r-down < i+1 for t,r in packets.values())*8*SIZE
                                              for i in range(-4,9)], first_window_seconds=-4,
                      passed=bool(before and after and all(c.returncode == 0 for c in children)
                                  and max(after)>observed and observed-down < 10))
    except Exception as exc:
        report["error"] = repr(exc)
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
            child.wait()
        network.stop()
        out.write_text(json.dumps(report, indent=2))
        print(report)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    if len(sys.argv)>1:
        endpoint(sys.argv[1])
    else:
        sys.exit(run())
