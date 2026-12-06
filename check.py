import csv
from pcap_features import load_records

for r in csv.DictReader(open("captures.csv")):
    if r["status"] != "ok":
        continue
    try:
        df = load_records(r["pcap"])
        print(r["conv_id"], "records:", len(df), "duration:", round(df.t.max(), 1) if len(df) else 0)
    except Exception as e:
        print(r["conv_id"], "FAILED:", repr(e)[:80])