"""Opt-in testnet crash experiment; never uses real funds.

Starts the actual loopback HTTP runner, injects process death AFTER the RPC
accepts B's swap, restarts with the same private session, and checks the final
claim. No secret or signed-envelope contents enter the evidence output.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import requests

ROOT = Path(__file__).resolve().parent
URL = "http://127.0.0.1:8088"
HEADERS = {"Origin": URL, "X-Backstop": "testnet"}
WRAPPER = """
import os, runpy
from stellar_sdk import SorobanServer
original = SorobanServer.send_transaction
def send(self, envelope):
    result = original(self, envelope)
    print('BROADCAST', envelope.hash_hex(), result.status.value, flush=True)
    if os.environ.get('BACKSTOP_CRASH') == '1' and result.status.value in ('PENDING','DUPLICATE'):
        op = envelope.transaction.operations[0]
        fn = getattr(getattr(op, 'host_function', None), 'invoke_contract', None)
        if fn and fn.function_name.sc_symbol == b'replace':
            print('INJECTED_CRASH', envelope.hash_hex(), flush=True)
            os._exit(73)
    return result
SorobanServer.send_transaction = send
runpy.run_path('live.py', run_name='__main__')
"""

def call(action):
    attempts = 5 if action in ("status", "time", "refresh") else 1
    for attempt in range(attempts):
        data = requests.post(URL + "/" + action, headers=HEADERS, timeout=150).json()
        if not data["error"]:
            return data
        if attempt + 1 < attempts:
            time.sleep(3)
    raise AssertionError(data["error"])


def start(session, logfile, crash=False):
    proc = subprocess.Popen([sys.executable, "-c", WRAPPER, "--session", str(session)],
                           cwd=ROOT, env={**os.environ, "BACKSTOP_CRASH": "1" if crash else "0"},
                           stdout=logfile, stderr=subprocess.STDOUT)
    for _ in range(60):
        if proc.poll() is not None:
            raise RuntimeError("Runner failed to start")
        try:
            requests.get(URL, timeout=1).raise_for_status()
            return proc
        except requests.RequestException:
            time.sleep(.25)
    raise RuntimeError("Runner failed to start")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        session = Path(tmp) / "session"
        logpath = Path(tmp) / "runner.log"
        with logpath.open("w+") as log:
            proc = start(session, log, True)
            try:
                initial = call("create")
                assert initial["state"]["stakes"] == [1000, 0, 0]
                call("exit")
                try:
                    call("b")
                    raise AssertionError("Crash did not occur")
                except requests.ConnectionError:
                    pass
                assert proc.wait(timeout=10) == 73
                before = logpath.read_text()
                h = next(line.split()[1] for line in before.splitlines() if line.startswith("INJECTED_CRASH "))
                assert before.count("BROADCAST " + h) == 1
                proc = start(session, log)
                for i in range(20):
                    recovered = call("status")
                    if not recovered["pending"]:
                        break
                    time.sleep(2)
                else:
                    raise AssertionError("Lost response did not resolve")
                assert recovered["contract"] == initial["contract"]
                assert recovered["state"]["stakes"] == [400, 600, 0], recovered["state"]
                assert recovered["state"]["balances"] == [800, 600, 1200, 1200, 1000]
                assert recovered["state"]["revision"] == 1
                assert recovered["receipts"][-1]["hash"] == h
                assert recovered["receipts"][-1]["status"] == "SUCCESS"
                assert logpath.read_text().count("BROADCAST " + h) == 1
                print("Recovered B swap without extra broadcast:", h, flush=True)
                c = call("c")
                assert c["state"]["stakes"] == [0, 600, 400]
                while c["now"] < c["state"]["end"]:
                    time.sleep(min(5, max(1, c["state"]["end"] - c["now"])))
                    c = call("time")
                final = call("claim")
                assert final["state"]["balances"] == [1200, 600, 800, 2200, 0]
                assert final["state"]["paid"] == 1000
                assert len(final["receipts"]) == 6
                print(json.dumps({"contract": final["contract"], "crashed_hash": h,
                                  "before": initial["state"], "recovered": recovered["state"],
                                  "final": final["state"], "receipts": final["receipts"],
                                  "recovery_extra_broadcasts": 0}, indent=2), flush=True)
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=10)
                print(logpath.read_text(), file=sys.stderr)


if __name__ == "__main__":
    main()
