import subprocess, io
import pandas as pd
import numpy as np

SERVICE_HOSTS = {            # substrings of the SNI; verify with the tshark command below
    "claude": ["claude.ai"],
    "chatgpt": ["chatgpt.com"],
    "qwen":   ["qwen.ai", "aliyun"],
}

SEG = {                      # per-service segmentation settings
    "default": dict(min_records=25, gap=3.0, warmup=9.0),
    "qwen":    dict(min_records=25, gap=3.0, warmup=9.0),
}

def seg_params(service):
    return SEG.get(service, SEG["default"])

def _tshark(pcap, args):
    return subprocess.check_output(["tshark", "-r", pcap] + args).decode(errors="ignore")

def load_records(pcap, hosts=None):
    # 1) streams whose ClientHello names the service
    matched = set()
    if hosts:
        hello = _tshark(pcap, ["-Y", "tls.handshake.type==1", "-T", "fields", "-E", "separator=|",
                               "-e", "tcp.stream", "-e", "tls.handshake.extensions_server_name"])
        for line in hello.splitlines():
            p = line.split("|")
            if len(p) == 2 and p[1] in hosts:
                matched.add(p[0])

    # 2) all application-data records
    out = _tshark(pcap, ["-Y", "tcp.len>0 && tcp.port==443", "-T", "fields", "-E", "separator=|",
                         "-e", "frame.time_epoch", "-e", "ip.src", "-e", "tcp.stream", "-e", "tcp.len"])
    rows = []
    for line in out.splitlines():
        p = line.split("|")
        if len(p) == 4 and p[3]:
            rows.append((float(p[0]), p[1], p[2], float(p[3])))
    df = pd.DataFrame(rows, columns=["t", "src", "stream", "len"])
    df = df.drop_duplicates(subset=["t", "src", "stream", "len"])   # drop retransmitted copies
    df = df[df.len < 1400]          

    # 3) among matched streams, keep the one with the most bytes; otherwise warn and fall back
    if df.empty:
        print(f"SKIP: no TLS application data in {pcap}")
        return df.reindex(columns=["t", "src", "len"])
    pool = df[df.stream.isin(matched)] if matched else df
    if pool.empty:
        print(f"SKIP: no matching stream in {pcap}")
        return df.iloc[0:0][["t", "src", "len"]]
    
    stats = pool.groupby("stream").agg(n=("len", "size"), span=("t", lambda s: s.max() - s.min()))
    stats = stats[stats.span >= 10]            # the chat stream lasts many seconds
    if stats.empty:
        print(f"SKIP: no long-lived stream in {pcap}")
        return df.iloc[0:0][["t", "src", "len"]]
    chosen = stats.n.idxmax()
    df = df[df.stream == chosen]
    df = df.sort_values("t").reset_index(drop=True)
    df["t"] -= df.t.min()
    print(f"   chose stream {chosen} in {pcap}")
    return df[["t", "src", "len"]]

def segment_turns(df, client_ip, min_records=15, gap=4.0, warmup=3.0):
    df = df[df.t >= warmup].copy().sort_values("t").reset_index(drop=True)
    df["up"] = df.src == client_ip
    down = df[~df.up]
    burst = (down.t.diff() > gap).cumsum()                 # new burst after an idle gap
    sizes = burst.map(burst.value_counts())                # records per burst
    kept = down[sizes >= min_records]                      # drop tiny control bursts
    ends = np.sort(kept.groupby(burst[kept.index]).t.max().values)
    # a record belongs to the first kept burst that ends at or after it
    df["turn"] = np.searchsorted(ends, df.t.values, side="left") + 1
    return df[df.turn <= len(ends)]

def conv_features(df):
    down = df[~df.up]
    up = df[df.up]
    per_turn = down.groupby("turn").agg(n=("len", "size"), bytes=("len", "sum"),
                                        dur=("t", lambda s: s.max() - s.min()))
    q = down.len.quantile([0.1, 0.5, 0.9])
    span = max(down.t.max() - down.t.min(), 1) if len(down) else 1

    out = {
        "n_turns": df.turn.nunique(),
        "total_down_bytes": down.len.sum(),
        "mean_down_rec": down.len.mean(), "std_down_rec": down.len.std(),
        "mean_resp_records": per_turn.n.mean(),
        "mean_resp_dur": per_turn.dur.mean(),
        "up_size_growth": up.len.iloc[-1] - up.len.iloc[0] if len(up) > 1 else 0,
        "mean_gap": df.t.diff().mean(),
    }
    out.update({
        "down_q10": q[0.1], "down_q50": q[0.5], "down_q90": q[0.9],
        "frac_small": (down.len < 100).mean(),
        "frac_mid": ((down.len >= 100) & (down.len < 300)).mean(),
        "first_turn_records": per_turn.n.iloc[0] if len(per_turn) else 0,
        "first_turn_dur": per_turn.dur.iloc[0] if len(per_turn) else 0,
        "max_turn_records": per_turn.n.max() if len(per_turn) else 0,
        "records_per_sec": len(down) / span,
        "up_mean": up.len.mean() if len(up) else 0,
        "up_max": up.len.max() if len(up) else 0,
    })
    return out