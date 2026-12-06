import pandas as pd

p = pd.read_csv("prompts.csv")
c = pd.read_csv("captures.csv")
ok = c[c.status == "ok"]
n_services = ok.groupby("conv_id").service.nunique()
full = set(n_services[n_services == 3].index)        # captured on all three services

cap = p.conv_id.isin(full)

# everything defaults to train, except rows you explicitly held out
p.loc[p.split != "heldout", "split"] = "train"

# test = a fixed random 4 per class, chosen only from fully captured conversations
for label, g in p[cap & (p.split != "heldout")].groupby("label"):
    test_idx = g.sample(n=min(4, len(g)), random_state=11).index
    p.loc[test_idx, "split"] = "test"

p.to_csv("prompts.csv", index=False)
print(pd.crosstab(p.label, p.split))
print("captured on all 3 services:", len(full))