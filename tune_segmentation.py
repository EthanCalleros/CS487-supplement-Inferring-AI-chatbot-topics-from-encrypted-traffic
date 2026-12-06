import csv
from pcap_features import load_records, segment_turns, SERVICE_HOSTS, seg_params

rows = [r for r in csv.DictReader(open("captures.csv")) if r["status"] == "ok"]
data = []
for r in rows:
    recs = load_records(r["pcap"], hosts=SERVICE_HOSTS.get(r["service"]))
    if recs.empty:
        print("skipping", r["conv_id"], "(empty capture)")
        continue
    data.append((recs, r["client_ip"], int(r["n_turns"]), r["service"]))

for warmup in (3, 6, 8, 10):
    for gap in (2, 3, 4):
        for min_records in (15, 25, 40):
            err = 0
            for df, ip, n, svc in data:
                p = {**seg_params(svc), "warmup": warmup, "gap": gap, "min_records": min_records}
                err += abs(segment_turns(df, ip, **p).turn.nunique() - n)
            print(f"warmup={warmup} gap={gap} min_records={min_records} total_abs_error={err}")