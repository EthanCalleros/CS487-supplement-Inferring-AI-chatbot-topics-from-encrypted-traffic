import pandas as pd

d = pd.read_csv("prompts.csv")
d["split"] = "train"
for label, g in d.groupby("label"):
    d.loc[g.sample(n=12, random_state=7).index, "split"] = "test"

# --- leakage check: same first prompt must not appear in both splits ---
d["first_prompt"] = d.turns_json.apply(lambda s: __import__("json").loads(s)[0])
splits_per_prompt = d.groupby("first_prompt").split.nunique()
leaky = splits_per_prompt[splits_per_prompt > 1].index
print("first prompts in both splits:", len(leaky))
d.loc[d.first_prompt.isin(leaky), "split"] = "train"      # move all copies to train
# ----------------------------------------------------------------------

d = d.drop(columns="first_prompt")
d.to_csv("prompts.csv", index=False)
print(pd.crosstab(d.label, d.split))
print(pd.crosstab(d.n_turns, d.split))