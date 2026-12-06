import csv, collections, ipaddress, subprocess
from pathlib import Path
import pandas as pd
from pcap_features import SERVICE_HOSTS

FIELDS = ["conv_id", "service", "pcap", "status", "error", "client_ip",
          "sni", "label", "n_turns", "split", "ts"]

def client_ip(pcap):
    out = subprocess.check_output(["tshark", "-r", str(pcap), "-Y", "tcp.port==443", "-T", "fields",
                                   "-e", "ip.src", "-e", "ip.dst"]).decode(errors="ignore")
    c = collections.Counter()
    for line in out.splitlines():
        for a in line.split("\t"):
            try:
                if ipaddress.ip_address(a).is_private:
                    c[a] += 1
            except ValueError:
                pass
    return c.most_common(1)[0][0]

prompts = pd.read_csv("prompts.csv").set_index("conv_id")
rows = []
for f in sorted(Path("captures").glob("*.pcap")):
    conv, service = f.stem.split("_", 1)
    p = prompts.loc[conv]
    rows.append(dict(conv_id=conv, service=service, pcap=str(f), status="ok", error="",
                     client_ip=client_ip(f), sni=SERVICE_HOSTS[service][0],
                     label=p["label"], n_turns=int(p["n_turns"]), split=p["split"],
                     ts=int(f.stat().st_mtime)))

with open("captures.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, FIELDS)
    w.writeheader()
    w.writerows(rows)

print(len(rows), "rows")
print(pd.Series([r["service"] for r in rows]).value_counts())
print("client IPs seen:", sorted({r["client_ip"] for r in rows}))