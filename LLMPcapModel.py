import numpy as np, pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import StratifiedGroupKFold, cross_val_predict
from sklearn.metrics import f1_score, classification_report, confusion_matrix

# Make true when you went results
RUN_FINAL = True

try:
    from lightgbm import LGBMClassifier
    def make_model():
        return LGBMClassifier(n_estimators=200, learning_rate=0.05, num_leaves=7,
                              min_child_samples=3, class_weight="balanced", verbose=-1)
except ImportError:
    def make_model():
        return RandomForestClassifier(n_estimators=300, class_weight="balanced", random_state=0)

df = pd.read_csv("features.csv")
df = df[df.turns_detected_error == 0].copy()
df["group"] = df.conv_id                      # same prompts across services share a conv_id

META = ["conv_id", "service", "label", "subtopic", "n_turns", "split",
        "n_turns_detected", "turns_detected_error", "group"]
ALL = [c for c in df.columns if c not in META]
LENGTH_ONLY = ["total_down_bytes"]

train = df[df.split == "train"].reset_index(drop=True)
test = df[df.split == "test"].reset_index(drop=True)

def cv_score(model_fn, cols, data, label="label"):
    X = data[cols].fillna(0); y = data[label]
    n_splits = min(5, y.value_counts().min(), data.group.nunique())
    if n_splits < 2:
        return float("nan"), None
    cv = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=0)
    pred = cross_val_predict(model_fn(), X, y, cv=cv, groups=data.group)
    return f1_score(y, pred, average="macro"), pred

print("== Grouped CV on train (macro-F1) ==")
print("dummy         :", round(cv_score(lambda: DummyClassifier(strategy="most_frequent"), ALL, train)[0], 3))
print("length only   :", round(cv_score(make_model, LENGTH_ONLY, train)[0], 3))
f1, pred = cv_score(make_model, ALL, train)
print("all features  :", round(f1, 3))
print(confusion_matrix(train.label, pred))

print("\n== Per service (CV within service) ==")
for s, g in train.groupby("service"):
    g = g.reset_index(drop=True)
    print(s, round(cv_score(make_model, ALL, g)[0], 3))

print("\n== Leave-one-service-out ==")
for s in train.service.unique():
    tr, te = train[train.service != s], train[train.service == s]
    m = make_model().fit(tr[ALL].fillna(0), tr.label)
    print("held out", s, round(f1_score(te.label, m.predict(te[ALL].fillna(0)), average="macro"), 3))

print("\n== Depth (n_turns) regression check ==")
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import cross_val_predict as cvp
reg = RandomForestRegressor(n_estimators=300, random_state=0)
p = cvp(reg, train[ALL].fillna(0), train.n_turns, cv=StratifiedGroupKFold(5, shuffle=True, random_state=0)
        .split(train, train.n_turns, train.group))
print("MAE turns:", round(np.mean(np.abs(p - train.n_turns)), 2))

from sklearn.dummy import DummyClassifier

if len(test) and RUN_FINAL:
    print("\n== FINAL TEST (run once, after you stop tuning) ==")
    m = make_model().fit(train[ALL].fillna(0), train.label)
    pt = m.predict(test[ALL].fillna(0))
    print(classification_report(test.label, pt))

    for name, model, cols in [("dummy", DummyClassifier(strategy="most_frequent"), ALL),
                              ("length only", make_model(), LENGTH_ONLY)]:
        model.fit(train[cols].fillna(0), train.label)
        print(name, "test macro-F1:",
              round(f1_score(test.label, model.predict(test[cols].fillna(0)), average="macro"), 3))

