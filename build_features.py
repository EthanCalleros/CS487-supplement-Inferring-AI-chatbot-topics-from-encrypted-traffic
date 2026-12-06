import csv, pandas as pd
from pcap_features import load_records, segment_turns, conv_features, SERVICE_HOSTS, seg_params
import json

prompts = pd.read_csv("prompts.csv").set_index("conv_id")

rows = []
for r in csv.DictReader(open("captures.csv")):
    if r["status"] != "ok":
        continue
    recs = load_records(r["pcap"], hosts=SERVICE_HOSTS.get(r["service"]))
    if recs.empty:
        print("skipping", r["conv_id"], "(empty capture)")
        continue
    df = segment_turns(recs, r["client_ip"], **seg_params(r["service"]))
    p = prompts.loc[r["conv_id"]]
    feats = conv_features(df)
    feats["n_turns_detected"] = feats.pop("n_turns")
    feats["turns_detected_error"] = feats["n_turns_detected"] - int(p["n_turns"])
    rows.append({"conv_id": r["conv_id"], "service": r["service"],
                 "label": p["label"], "subtopic": p["subtopic"],
                 "n_turns": int(p["n_turns"]), "split": p["split"], **feats})

out = pd.DataFrame(rows)
print(out.groupby(["service", "split"]).size().unstack(fill_value=0))
out.to_csv("features.csv", index=False)