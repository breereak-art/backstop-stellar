"""Disposable Stellar testnet accounts only. All secrets stay in memory."""

from stellar_sdk.soroban_rpc import AuthMode
from stellar_sdk import (
    Asset,
    Network,
    Keypair,
    TransactionBuilder,
    SorobanServer,
    Address,
    scval,
    xdr,
)
from stellar_sdk.auth import authorize_entry
import requests, time, hashlib
from pathlib import Path

net = Network.TESTNET_NETWORK_PASSPHRASE
rpc = SorobanServer("https://soroban-testnet.stellar.org")
fee = Keypair.random()
keys = [Keypair.random() for _ in range(4)]
a, b, c, p = [k.public_key for k in keys]
asset = Asset.native().contract_id(net)
addr = scval.to_address
amount = lambda n: scval.to_int128(n * 10**7)
rev = scval.to_uint32


def tx():
    return TransactionBuilder(rpc.load_account(fee.public_key), net, 10000).set_timeout(
        90
    )


def run(builder, label, classic=False):
    env = builder.build()
    if not classic:
        sim = rpc.simulate_transaction(env, auth_mode=AuthMode.RECORD_ALL_NOROOT)
        assert not sim.error, sim.error
        env = rpc.prepare_transaction(env, sim, use_upgraded_auth=False)
        op = env.transaction.operations[0]
        height = rpc.get_latest_ledger().sequence
        for i, entry in enumerate(op.auth):
            cred = entry.credentials.address or entry.credentials.address_v2
            if cred:
                who = Address.from_xdr_sc_address(cred.address).address
                key = next(k for k in keys if k.public_key == who)
                op.auth[i] = authorize_entry(entry, key, height + 40, net)
        if op.auth:
            second = rpc.simulate_transaction(env, auth_mode=AuthMode.ENFORCE)
            assert not second.error, second.error
            env = rpc.prepare_transaction(env, second, use_upgraded_auth=False)
    env.sign(fee)
    receipts.append(dict(action=label, hash=env.hash_hex(), ledger=None))
    result = rpc.send_transaction(env)
    print(label, result.status.value, result.hash)
    assert result.status.value in ("PENDING", "DUPLICATE"), result.error_result_xdr
    for _ in range(45):
        time.sleep(2)
        got = rpc.get_transaction(result.hash)
        if got.status.value == "SUCCESS":
            receipts[-1]["ledger"] = got.ledger
            if classic:
                return
            meta = xdr.TransactionMeta.from_xdr(got.result_meta_xdr)
            return scval.to_native((meta.v4 or meta.v3).soroban_meta.return_value)
        assert got.status.value == "NOT_FOUND", got.result_xdr
    raise TimeoutError(result.hash)


def call(name, args):
    return tx().append_invoke_contract_function_op(contract, name, args)


def read(cid, name, args):
    sim = rpc.simulate_transaction(
        tx().append_invoke_contract_function_op(cid, name, args).build()
    )
    assert not sim.error, sim.error
    return scval.to_native(xdr.SCVal.from_xdr(sim.results[0].xdr))


import json
from http.server import BaseHTTPRequestHandler, HTTPServer

if not __debug__:
    raise RuntimeError("Run Python without optimization")
root = Path(__file__).resolve().parent
wasm = (root / "proof/backstop.wasm").read_bytes()
digest = hashlib.sha256(wasm).hexdigest()
assert digest == "5bd8717b4f4d655aa356d6741d314f51c14f5ebb42580a77baf1037f70fe0cc0"
receipts = []
contract = None
rejected = False
snapshot = {}
unit = 10**7
origin = "http://127.0.0.1:8088"


def clock():
    result = requests.post(
        "https://soroban-testnet.stellar.org",
        json={"jsonrpc": "2.0", "id": 1, "method": "getHealth"},
        timeout=10,
    ).json()["result"]
    return int(result["latestLedgerCloseTime"])


def create():
    global contract
    assert rpc.get_network().passphrase == net
    requests.get(
        "https://friendbot.stellar.org/", params={"addr": fee.public_key}, timeout=60
    ).raise_for_status()
    setup = tx()
    for k in keys:
        setup.append_create_account_op(k.public_key, "1200")
    run(setup, "Fund accounts", True)
    run(tx().append_upload_contract_wasm_op(wasm), "Upload Wasm")
    end = clock() + 105
    contract = run(
        tx().append_create_contract_op(
            digest,
            fee.public_key,
            [addr(asset), addr(p), addr(a), amount(1000), scval.to_uint64(end)],
        ),
        "Lock 1,000",
    ).address


def refresh():
    global snapshot
    t = read(contract, "state", [])
    balances = [read(asset, "balance", [addr(x)]) for x in (a, b, c, p, contract)]
    shares = {k.address: v for k, v in t["stakes"].items()}
    stakes = [shares.get(k, 0) for k in (a, b, c)]
    paid = balances[3] - 1200 * unit
    assert t["payee"].address == p and t["asset"].address == asset
    assert sum(stakes) == balances[-1] == t["due"]
    assert paid + balances[-1] == t["face"] == 1000 * unit
    assert sum(balances) == 4800 * unit
    assert all(n >= 0 and n % unit == 0 for n in balances + stakes)
    snapshot = dict(
        balances=[n // unit for n in balances],
        stakes=[n // unit for n in stakes],
        paid=paid // unit,
        revision=t["revision"],
        end=t["maturity"],
        ledger=rpc.get_latest_ledger().sequence,
    )


def perform(action):
    global rejected
    if action == "create" and not receipts:
        create()
    elif action == "refresh" and contract:
        refresh()
        return
    elif action in ("status", "time"):
        return
    else:
        assert contract and snapshot and receipts[-1]["ledger"]
        now = clock()
        r = snapshot["revision"]
        if action == "claim":
            assert now >= snapshot["end"] and snapshot["balances"][-1]
            run(call("claim", []), "Claim")
        else:
            assert now < snapshot["end"]
            if action == "exit" and r == 0 and not rejected:
                # No withdrawal endpoint. Attempt to self-replace without new capital.
                sim = rpc.simulate_transaction(
                    call("replace", [addr(a), addr(a), amount(1000), rev(0)]).build()
                )
                assert sim.error and "HostError" in sim.error
                rejected = True
            elif action == "b" and r == 0 and rejected:
                run(
                    call("replace", [addr(a), addr(b), amount(600), rev(0)]),
                    "B replaces 600",
                )
            elif action == "c" and r == 1 and rejected:
                run(
                    call("replace", [addr(a), addr(c), amount(400), rev(1)]),
                    "C replaces 400",
                )
            else:
                raise ValueError()
    refresh()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, data, mime):
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Host") != origin[7:]:
            return self.send_error(403)
        files = {
            "/": ("live.html", "text/html"),
            "/index.html": ("index.html", "text/html"),
            "/local.html": ("local.html", "text/html"),
            "/proof/testnet.txt": ("proof/testnet.txt", "text/plain"),
            "/proof/transactions.json": ("proof/transactions.json", "application/json"),
        }
        if self.path not in files:
            return self.send_error(404)
        path, mime = files[self.path]
        self.reply((root / path).read_bytes(), mime + "; charset=utf-8")

    def do_POST(self):
        if (
            self.headers.get("Host") != origin[7:]
            or self.headers.get("Origin") != origin
            or self.headers.get("X-Backstop") != "testnet"
            or self.headers.get("Content-Length", "0") != "0"
        ):
            return self.send_error(403)
        error = None
        now = None
        try:
            perform(self.path[1:])
            if contract:
                now = clock()
        except Exception as exc:
            error = type(exc).__name__
        data = dict(
            error=error,
            now=now,
            contract=contract,
            accounts=[a, b, c, p],
            receipts=receipts,
            rejected=rejected,
            state=snapshot,
        )
        self.reply(json.dumps(data).encode(), "application/json")


if __name__ == "__main__":
    print("Disposable testnet session at", origin, flush=True)
    HTTPServer(("127.0.0.1", 8088), Handler).serve_forever()
