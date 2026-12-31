"""Prepare a rooted Nox (or other emulator) instance to reach the local
Whiteout Survival Python server.

What it does through adb (the emulator must be rooted; Nox ships with root):
  * rewrites /system/etc/hosts with the same mapping as the phone Magisk
    module (tools/probe_magisk_hosts.py): login/gateway/CDN domains -> PC IP;
  * adds an iptables nat OUTPUT DNAT rule for TCP 30101 -> PC_IP:30101
    (idempotent; matches the phone's /data/local/tmp/wos_service.sh rule);
  * verifies the mapping and lists the active rule.

The server itself keeps listening on 0.0.0.0:30101.

Usage:
  python -X utf8 tools/nox_setup.py --serial 127.0.0.1:62001 --host 192.168.1.107
  python -X utf8 tools/nox_setup.py --serial 127.0.0.1:62001 --check
"""
from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_ADB = r"C:\Users\swart\Desktop\OneDrive\platform-tools\adb.exe"
HOST_DOMAINS = [
    "gof-login-formal-ga.centurygame.com",
    "gof-login-formal-aka.centurygame.com",
    "k8s-gofforma-gatewayf-f671049200-af7529549f23ad1f.elb.us-west-2.amazonaws.com",
    "gof-gloabl-cdn.akamaized.net",
]


def adb_bin() -> str:
    for p in (DEFAULT_ADB, r"C:\Users\swart\AppData\Local\Android\Sdk\platform-tools\adb.exe"):
        if pathlib.Path(p).exists():
            return p
    return "adb"


def run(adb: str, serial: str, args: list[str], timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run([adb, "-s", serial] + args, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def shell(adb: str, serial: str, cmd: str, timeout: int = 30) -> subprocess.CompletedProcess:
    return run(adb, serial, ["shell", cmd], timeout=timeout)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--adb", default=adb_bin())
    ap.add_argument("--serial", default="127.0.0.1:62001")
    ap.add_argument("--host", default="192.168.1.107", help="PC LAN IP running the game server")
    ap.add_argument("--check", action="store_true", help="only verify connectivity/hosts/rules")
    args = ap.parse_args()
    adb, serial, host = args.adb, args.serial, args.host

    if ":" in serial:
        r = subprocess.run([adb, "connect", serial], capture_output=True, text=True, timeout=15)
        print("connect:", r.stdout.strip() or r.stderr.strip())
    r = run(adb, serial, ["get-state"])
    if r.stdout.strip() != "device":
        print("device not online:", serial, r.stdout.strip(), r.stderr.strip())
        return 2
    model = shell(adb, serial, "getprop ro.product.model; getprop ro.build.version.release; getprop ro.product.cpu.abilist")
    print("device:", " | ".join(x.strip() for x in model.stdout.splitlines() if x.strip()))
    ident = shell(adb, serial, "id").stdout.strip()
    print("id:", ident)
    if "uid=0" not in ident and not args.check:
        print("not root; trying adb root ...")
        run(adb, serial, ["root"])
        time.sleep(2.0)
        r = subprocess.run([adb, "connect", serial], capture_output=True, text=True, timeout=15)
        time.sleep(1.0)
        ident = shell(adb, serial, "id").stdout.strip()
        print("id after root:", ident)
        if "uid=0" not in ident:
            print("ERROR: emulator is not rooted; enable Root in Nox settings")
            return 3

    if not args.check:
        hosts = "127.0.0.1       localhost\n::1             ip6-localhost\n"
        for d in HOST_DOMAINS:
            hosts += "%s %s\n" % (host, d)
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="nox_setup_")) / "hosts"
        tmp.write_text(hosts, encoding="utf-8", newline="\n")
        run(adb, serial, ["push", str(tmp), "/data/local/tmp/wos_hosts"])
        shell(adb, serial, "mount -o rw,remount /system 2>/dev/null || mount -o rw,remount,rw /system 2>/dev/null; "
                           "cp /data/local/tmp/wos_hosts /system/etc/hosts && chmod 644 /system/etc/hosts; "
                           "sync")
        rule = ("-t nat -C OUTPUT -p tcp --dport 30101 -j DNAT --to-destination %s:30101" % host,)
        chk = shell(adb, serial, "iptables %s 2>/dev/null; echo rc=$?" % rule[0])
        if "rc=0" not in chk.stdout:
            add = shell(adb, serial, "iptables -t nat -A OUTPUT -p tcp --dport 30101 -j DNAT --to-destination %s:30101; echo rc=$?" % host)
            print("iptables add:", add.stdout.strip(), add.stderr.strip())

    hosts_now = shell(adb, serial, "cat /system/etc/hosts")
    print("--- /system/etc/hosts ---")
    print(hosts_now.stdout.strip())
    rules = shell(adb, serial, "iptables -t nat -S OUTPUT 2>&1 | grep 30101 || true")
    print("--- nat OUTPUT rules (30101) ---")
    print(rules.stdout.strip())
    ok_hosts = all(d in hosts_now.stdout and host in hosts_now.stdout for d in HOST_DOMAINS)
    ok_rule = ("30101" in rules.stdout and host in rules.stdout)
    print("hosts_ok=%s iptables_ok=%s" % (ok_hosts, ok_rule))
    return 0 if (ok_hosts and ok_rule) else 1


if __name__ == "__main__":
    raise SystemExit(main())
