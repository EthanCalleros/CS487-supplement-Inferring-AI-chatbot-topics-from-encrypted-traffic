import argparse, csv, json, random, shutil, signal, socket, subprocess, time
from pathlib import Path

DUMPCAP = shutil.which("dumpcap") or r"C:\Program Files\Wireshark\dumpcap.exe"
FIELDS = ["conv_id", "service", "pcap", "status", "error", "client_ip",
          "sni", "label", "n_turns", "split", "ts"]

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PROFILE = r"C:\chrome-capture"

START_URL = {
    "claude":  "https://claude.ai/new",
    "chatgpt": "https://chatgpt.com/",
    "qwen":    "https://chat.qwen.ai/",     # confirm the current Qwen chat URL
}

def launch_browser(service):
    url = START_URL.get(service)
    if not url:
        raise SystemExit(f"No START_URL for '{service}'. Add it to START_URL.")
    subprocess.Popen([CHROME, f"--user-data-dir={PROFILE}", "--disable-extensions",
                      "--disable-quic", "--no-first-run", url])

def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.connect(("8.8.8.8", 80))          # no packets sent; just picks the outbound interface
    ip = s.getsockname()[0]
    s.close()
    return ip


def copy_to_clipboard(text):
    try:
        subprocess.run(["clip"], input=text.encode("utf-16le"), check=True, timeout=5)
        return True
    except Exception:
        return False


def start_capture(pcap, iface, quic):
    flt = "tcp port 443" + (" or udp port 443" if quic else "")
    p = subprocess.Popen([DUMPCAP, "-i", str(iface), "-f", flt, "-F", "pcap", "-w", str(pcap)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    time.sleep(2.0)
    if p.poll() is not None:
        raise SystemExit("dumpcap exited immediately: run as Administrator and check --iface")
    return p


def stop_capture(p):
    time.sleep(2.0)                      # let trailing packets arrive
    p.send_signal(signal.CTRL_BREAK_EVENT)
    try:
        p.wait(timeout=10)
    except subprocess.TimeoutExpired:
        p.terminate(); p.wait()


def run_one(conv, service, sni, outdir, iface, quic, client_ip):
    pcap = outdir / f"{conv['conv_id']}_{service}.pcap"
    turns = json.loads(conv["turns_json"])
    print(f"\n=== {conv['conv_id']} | {service} | {conv['label']} | {len(turns)} turn(s) ===")
    input(f"Close all {service} tabs and the desktop app. Press Enter to START capture... ")
    cap = start_capture(pcap, iface, quic)
    input("Capture is running. Press Enter to launch the capture browser... ")
    launch_browser(service)
    input("Press Enter when the chat page has loaded... ")
    time.sleep(random.uniform(3, 5))
    time.sleep(random.uniform(3, 5))      # quiet baseline before the first message
    status, quit_now = "ok", False
    try:
        for i, text in enumerate(turns):
            copied = copy_to_clipboard(text)
            print(f"\nTurn {i+1}/{len(turns)}" + (" (copied to clipboard)" if copied else ""))
            print(f"  {text}")
            cmd = input("Send it. When the reply has FULLY finished, press Enter "
                        "[d = discard this conversation, q = discard and quit]: ").strip().lower()
            if cmd in ("d", "q"):
                status, quit_now = "discarded", cmd == "q"
                break
            if i < len(turns) - 1:
                time.sleep(random.uniform(1, 4))     # small extra jitter on top of your own pauses
        input("Last reply finished. Close the private window now, then press Enter to STOP capture... ")
    finally:
        stop_capture(cap)
    if status != "ok":
        pcap.unlink(missing_ok=True)
    elif pcap.stat().st_size < 20_000:
        print("ERROR: pcap is nearly empty, so this conversation is marked failed. "
          "Check Administrator, --iface, and QUIC.")
        status = "failed"
        pcap.unlink(missing_ok=True)
    row = dict(conv_id=conv["conv_id"], service=service, pcap=str(pcap), status=status, error="",
               client_ip=client_ip, sni=sni, label=conv["label"], n_turns=conv["n_turns"],
               split=conv["split"], ts=int(time.time()))
    return row, quit_now


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--iface", default="2")                    # from: dumpcap -D (2 = your Wi-Fi)
    ap.add_argument("--service", required=True)                # your label, e.g. claude, svc_a, svc_b
    ap.add_argument("--sni", required=True)                    # e.g. claude.ai
    ap.add_argument("--per-class", type=int, default=0)        # e.g. 12 -> 12 convs per class
    ap.add_argument("--max-turns", type=int, default=8)        # skip longer conversations
    ap.add_argument("--limit", type=int, default=0)            # stop after N this session
    ap.add_argument("--quic", action="store_true")             # also capture udp 443
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--only", default="")      # e.g. --only c001,c004
    a = ap.parse_args()

    outdir = Path("captures"); outdir.mkdir(exist_ok=True)
    log = Path("captures.csv")
    if not log.exists():
        with log.open("w", newline="") as f:
            csv.DictWriter(f, FIELDS).writeheader()

    done = {(r["conv_id"], r["service"]) for r in csv.DictReader(log.open()) if r["status"] == "ok"}

    convs = [c for c in csv.DictReader(open("prompts.csv")) if int(c["n_turns"]) <= a.max_turns]
    if a.per_class:                                            # same subset for every service
        picked = []
        for label in ("coding", "casual", "other"):
            picked += [c for c in convs if c["label"] == label][: a.per_class]
        convs = picked
    jobs = [c for c in convs if (c["conv_id"], a.service) not in done]
    if a.only:
        wanted = set(a.only.split(","))
        jobs = [c for c in jobs if c["conv_id"] in wanted]
    random.Random(a.seed).shuffle(jobs)                        # interleave classes
    if a.limit:
        jobs = jobs[: a.limit]

    ip = local_ip()
    print(f"{len(jobs)} conversations to go for '{a.service}'. Client IP: {ip}")
    for conv in jobs:
        row, quit_now = run_one(conv, a.service, a.sni, outdir, a.iface, a.quic, ip)
        with log.open("a", newline="") as f:
            csv.DictWriter(f, FIELDS).writerow(row)
        if quit_now:
            break