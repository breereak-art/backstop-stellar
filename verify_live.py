
"""Check archived transaction IDs and expected role addresses offline."""

from stellar_sdk import TransactionEnvelope, Network, Address
from pathlib import Path
import json
import hashlib, sys

proof = Path(__file__).resolve().parent / "proof"
prefix = "dec25" if "--dec25" in sys.argv else "live"
records = json.loads((proof / f"{prefix}-ui.json").read_text())
txs = json.loads((proof / f"{prefix}-transactions.json").read_text())
a, b, c, p = records[0]["accounts"]
assert len(set([a, b, c, p])) == 4
roles = [set(), set(), {a, p}, {a, b}, {a, c}, {p}]
assert len(records) == 5 and len(txs) == 6
assert records[1]["rejected"] and records[0]["receipts"] == records[1]["receipts"]
for record, stakes in zip(
    records, [[1000, 0, 0], [1000, 0, 0], [400, 600, 0], [0, 600, 400], [0, 0, 0]]
):
    t = record["state"]
    assert not record["error"] and t["stakes"] == stakes
    assert sum(stakes) == t["balances"][4] == 1000 - t["paid"]
    assert sum(t["balances"]) == 4800
for receipt, expected in zip(records[-1]["receipts"], roles, strict=True):
    h = receipt["hash"]
    r = txs[h]
    assert r["status"] == "SUCCESS" and r["ledger"] == receipt["ledger"]
    env = TransactionEnvelope.from_xdr(
        r["envelopeXdr"], Network.TESTNET_NETWORK_PASSPHRASE
    )
    assert env.hash_hex() == h
    op = env.transaction.operations[0]
    wasm = (proof / "backstop.wasm").read_bytes()
    if receipt["action"] == "Upload Wasm":
        assert op.host_function.wasm == wasm
    if receipt["action"] == "Lock 1,000":
        assert (
            op.host_function.create_contract_v2.executable.wasm_hash.hash
            == hashlib.sha256(wasm).digest()
        )
    if expected and receipt["action"] != "Lock 1,000":
        assert (
            Address.from_xdr_sc_address(
                op.host_function.invoke_contract.contract_address
            ).address
            == records[0]["contract"]
        )
    signers = set()
    for entry in getattr(env.transaction.operations[0], "auth", []):
        cred = entry.credentials.address_v2 or entry.credentials.address
        if cred:
            signers.add(Address.from_xdr_sc_address(cred.address).address)
    assert signers == expected
    print(receipt["action"], r["ledger"], h, "role addresses", len(signers))
