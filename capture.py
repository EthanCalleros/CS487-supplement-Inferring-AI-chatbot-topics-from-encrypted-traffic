import argparse, csv, json, os, random, signal, socket, subprocess, time
from pathlib import Path
import shutil

MAX_TOKENS = 400          # keep identical across services


def make_claude():
    import anthropic
    return anthropic.Anthropic()

def chat_claude(client, messages):
    with client.messages.stream(model="claude-haiku-4-5", max_tokens=MAX_TOKENS, messages=messages) as s:
        return "".join(s.text_stream)

def make_openai_compat(base_url, key_env):
    def _make():
        from openai import OpenAI
        return OpenAI(base_url=base_url, api_key=os.environ[key_env])
    return _make

def chat_openai_compat(model):
    def _chat(client, messages):
        stream = client.chat.completions.create(model=model, messages=messages,
                                                max_tokens=MAX_TOKENS, stream=True)
        return "".join(c.choices[0].delta.content or "" for c in stream if c.choices)
    return _chat

# Fill in the two free services here (any OpenAI-compatible endpoint works).
SERVICES = {
    "claude": dict(host="api.anthropic.com", make=make_claude, chat=chat_claude),
    "svc_a":  dict(host="API_HOST_A", make=make_openai_compat("https://API_HOST_A/v1", "SVC_A_KEY"),
                   chat=chat_openai_compat("MODEL_A")),
    "svc_b":  dict(host="API_HOST_B", make=make_openai_compat("https://API_HOST_B/v1", "SVC_B_KEY"),
                   chat=chat_openai_compat("MODEL_B")),
    "qwen":   dict(host="dashscope-intl.aliyuncs.com",   # confirm the host for your region
                   make=make_openai_compat("https://dashscope-intl.aliyuncs.com/compatible-mode/v1", "DASHSCOPE_API_KEY"),
                   chat=chat_openai_compat("qwen-plus")),
}

def local_ip(host):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.connect((host, 443)); ip = s.getsockname()[0]; s.close()
    return ip

DUMPCAP = shutil.which("dumpcap") or r"C:\Program Files\Wireshark\dumpcap.exe"

def start_capture(pcap, host, iface):
    ips = {a[4][0] for a in socket.getaddrinfo(host, 443, socket.AF_INET)}
    flt = "tcp port 443"
    p = subprocess.Popen(
        [DUMPCAP, "-i", str(iface), "-f", flt, "-F", "pcap", "-U", "-w", str(pcap)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)   # needed for Ctrl+Break
    time.sleep(2.0)                      # let dumpcap finish initializing
    if p.poll() is not None:
        raise RuntimeError("dumpcap exited immediately: run as Administrator and check --iface")
    return p


def stop_capture(p):
    time.sleep(1.5)                      # let trailing packets arrive
    p.send_signal(signal.CTRL_BREAK_EVENT)   # graceful stop so the file is flushed
    try:
        p.wait(timeout=10)
    except subprocess.TimeoutExpired:
        p.terminate()
        p.wait()
    except subprocess.TimeoutExpired:
        print("WARNING: dumpcap didn't stop cleanly; the pcap may be empty.")
        p.terminate(); p.wait()

def run_one(conv, service, outdir, iface):
    cfg = SERVICES[service]
    pcap = outdir / f"{conv['conv_id']}_{service}.pcap"
    turns = json.loads(conv["turns_json"])
    cap = start_capture(pcap, cfg["host"], iface)
    status, err = "ok", ""
    try:
        client, messages = cfg["make"](), []          # fresh client = fresh connection
        for i, text in enumerate(turns):
            messages.append({"role": "user", "content": text})
            reply = cfg["chat"](client, messages)
            messages.append({"role": "assistant", "content": reply})
            if i < len(turns) - 1:
                time.sleep(random.uniform(2, 10))
    except Exception as e:
        status, err = "failed", repr(e)[:200]
    finally:
        stop_capture(cap)
    if status == "failed":
        pcap.unlink(missing_ok=True)
    return dict(conv_id=conv["conv_id"], service=service, pcap=str(pcap), status=status,
                error=err, client_ip=local_ip(cfg["host"]), label=conv["label"],
                n_turns=conv["n_turns"], split=conv["split"], ts=int(time.time()))

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--iface", default="1")          
    ap.add_argument("--limit", type=int, default=0)    # --limit 10 for the pilot
    ap.add_argument("--services", default="claude,svc_a,svc_b")
    a = ap.parse_args()

    outdir = Path("captures"); outdir.mkdir(exist_ok=True)
    log = Path("captures.csv")
    fields = ["conv_id","service","pcap","status","error","client_ip","label","n_turns","split","ts"]
    done = set()
    if log.exists():
        done = {(r["conv_id"], r["service"]) for r in csv.DictReader(log.open()) if r["status"] == "ok"}
    else:
        csv.DictWriter(log.open("w", newline=""), fields).writeheader()

    convs = list(csv.DictReader(open("prompts.csv")))
    jobs = [(c, s) for c in convs for s in a.services.split(",") if (c["conv_id"], s) not in done]
    random.shuffle(jobs)                               # interleave classes and services
    if a.limit: jobs = jobs[: a.limit]

    for conv, service in jobs:
        row = run_one(conv, service, outdir, a.iface)
        with log.open("a", newline="") as f:
            csv.DictWriter(f, fields).writerow(row)
        print(row["conv_id"], service, row["status"], row["error"])
        if row["status"] == "failed":
            time.sleep(60)                             # back off after errors or rate limits