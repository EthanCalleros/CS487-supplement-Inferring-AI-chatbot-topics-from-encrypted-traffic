import sys
import pandas as pd

service = sys.argv[1]
N = int(sys.argv[2]) if len(sys.argv) > 2 else 12

p = pd.read_csv("prompts.csv")
c = pd.read_csv("captures.csv")
ok = c[c.status == "ok"]
done_here = set(ok[ok.service == service].conv_id)
done_any = set(ok.conv_id)

train = p[p.split == "train"]
missing = train[train.conv_id.isin(done_any - done_here) & (train.n_turns <= 5)]
fresh = train[~train.conv_id.isin(done_any) & (train.n_turns <= 3)]

labels = ["coding", "casual", "other"]
miss = {l: list(missing[missing.label == l].conv_id) for l in labels}
frsh = {l: list(fresh[fresh.label == l].conv_id) for l in labels}
cnt = {l: int(((train.label == l) & train.conv_id.isin(done_here)).sum()) for l in labels}

picked = []
while len(picked) < N:
    avail = [l for l in labels if miss[l] or frsh[l]]
    if not avail:
        break
    l = min(avail, key=lambda x: cnt[x])
    picked.append(miss[l].pop(0) if miss[l] else frsh[l].pop(0))
    cnt[l] += 1

print("class counts on", service, "before:", {l: int(((train.label == l) & train.conv_id.isin(done_here)).sum()) for l in labels})
print(",".join(picked))