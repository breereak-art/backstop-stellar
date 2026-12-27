"""Read-only expiry probe: sign a synthetic envelope and NEVER broadcast it."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import time

from stellar_sdk import Keypair, Account, TransactionBuilder, Asset, SorobanServer
from recovery import Journal, NET

rpc = SorobanServer("https://soroban-testnet.stellar.org")
with TemporaryDirectory() as tmp:
    j = Journal(Path(tmp) / "session")
    try:
        k = Keypair.from_secret(j.data["keys"][0])
        head = rpc.get_latest_ledger()
        env = (TransactionBuilder(Account(k.public_key, 123), NET, 100)
               .add_time_bounds(0, head.close_time + 5)
               .append_payment_op(Keypair.random().public_key, Asset.native(), "1")
               .build())
        env.sign(k)
        r = j.prepare(env, "Never-broadcast expiry probe", head)
        for _ in range(15):
            j.recover(rpc, resend=False, polls=0)
            if not j.pending:
                break
            time.sleep(2)
        assert r["status"] == "EXPIRED_NOT_INCLUDED"
        print(json.dumps(j.public_receipts(), indent=2))
    finally:
        j.close()
