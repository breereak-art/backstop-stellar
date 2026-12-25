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
requests.get(
    "https://friendbot.stellar.org/", params={"addr": fee.public_key}, timeout=60
).raise_for_status()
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
    result = rpc.send_transaction(env)
    print(label, result.status.value, result.hash)
    assert result.status.value in ("PENDING", "DUPLICATE"), result.error_result_xdr
    for _ in range(45):
        time.sleep(2)
        got = rpc.get_transaction(result.hash)
        if got.status.value == "SUCCESS":
            print("confirmed", got.ledger)
            if classic:
                return
            meta = xdr.TransactionMeta.from_xdr(got.result_meta_xdr)
            return scval.to_native((meta.v4 or meta.v3).soroban_meta.return_value)
        assert got.status.value == "NOT_FOUND", got.result_xdr
    raise TimeoutError(result.hash)


print("Synthetic testnet XLM", a, b, c, p)
setup = tx()
for k in keys:
    setup.append_create_account_op(k.public_key, "1200")
run(setup, "setup", True)
wasm = Path("target/wasm32v1-none/release/backstop.wasm").read_bytes()
digest = hashlib.sha256(wasm).hexdigest()
print("sha256", digest)
run(tx().append_upload_contract_wasm_op(wasm), "upload")
end = int(time.time()) + 120
contract = run(
    tx().append_create_contract_op(
        digest,
        fee.public_key,
        [addr(asset), addr(p), addr(a), amount(1000), scval.to_uint64(end)],
    ),
    "lock",
).address
print("contract", contract, "maturity", end)


def call(name, args):
    return tx().append_invoke_contract_function_op(contract, name, args)


def read(cid, name, args):
    sim = rpc.simulate_transaction(
        tx().append_invoke_contract_function_op(cid, name, args).build()
    )
    assert not sim.error, sim.error
    return scval.to_native(xdr.SCVal.from_xdr(sim.results[0].xdr))


def check(expected):
    values = [read(asset, "balance", [addr(x)]) for x in (a, b, c, p, contract)]
    state = read(contract, "state", [])
    print("A B C beneficiary escrow (stroops)", values, "due", state["due"])
    assert values == [i * 10**7 for i in expected]
    assert sum(state["stakes"].values()) == state["due"] == values[-1]


check([200, 1200, 1200, 1200, 1000])
for name, args in [
    ("claim", []),
    ("replace", [addr(a), addr(a), amount(1000), rev(0)]),
]:
    assert rpc.simulate_transaction(call(name, args).build()).error
    print(name, "rejected in simulation")
run(call("replace", [addr(a), addr(b), amount(600), rev(0)]), "replace B")
check([800, 600, 1200, 1200, 1000])
run(call("replace", [addr(a), addr(c), amount(400), rev(1)]), "replace C")
check([1200, 600, 800, 1200, 1000])
time.sleep(max(0, end - time.time() + 8))
run(call("claim", []), "claim")
check([1200, 600, 800, 2200, 0])
assert rpc.simulate_transaction(call("claim", []).build()).error
print("repeat claim rejected in simulation")

# Independent second obligation. B fronts 250, A funds it in full.
end = int(time.time()) + 120
contract = run(
    tx().append_create_contract_op(
        digest,
        fee.public_key,
        [addr(asset), addr(p), addr(b), amount(250), scval.to_uint64(end)],
    ),
    "second lock",
).address
print("contract", contract, "maturity", end)
check([1200, 350, 800, 2200, 250])
run(call("contribute", [addr(a), addr(b), amount(250), rev(0)]), "contribute")
check([950, 600, 800, 2450, 0])
