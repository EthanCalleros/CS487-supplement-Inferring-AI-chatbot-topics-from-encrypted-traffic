import subprocess, pandas as pd
pcap = r".\captures\c000_claude.pcap"

def ts(args):
    return subprocess.check_output(["tshark", "-r", pcap] + args).decode(errors="ignore")

hello = ts(["-Y", "tls.handshake.type==1", "-T", "fields", "-E", "separator=|",
            "-e", "tcp.stream", "-e", "tls.handshake.extensions_server_name"])
print("HELLO lines:")
for l in hello.splitlines():
    if "claude" in l:
        print(repr(l))

app = ts(["-Y", "tls.record.content_type==23", "-T", "fields", "-E", "separator=|",
          "-e", "tcp.stream", "-e", "tls.record.length"])
streams = pd.Series([l.split("|")[0] for l in app.splitlines() if l.strip()])
print("\nstreams with app data (top 10):")
print(streams.value_counts().head(10))