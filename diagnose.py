import csv
from pcap_features import load_records, segment_turns, SERVICE_HOSTS, seg_params

for r in csv.DictReader(open("captures.csv")):
    if r["status"] != "ok":
        continue
    recs = load_records(r["pcap"], hosts=SERVICE_HOSTS.get(r["service"]))
    if recs.empty:
        print(r["conv_id"], "EMPTY, skipping")
        continue
    t = segment_turns(recs, r["client_ip"], **seg_params(r["service"]))
    print(f'\n{r["conv_id"]} [{r["service"]}]: true={r["n_turns"]} detected={t.turn.nunique()} ...')
    down = t[t.src != r["client_ip"]]
    for k, g in down.groupby("turn"):
        print(f'  turn {k}: starts {g.t.min():6.1f}s  ends {g.t.max():6.1f}s  records={len(g)}')