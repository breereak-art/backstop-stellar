"""Testnet-only durable transaction journal. Never import production keys.

The journal is the write-ahead record: a signed envelope must be on disk before
the first send. Unknown outcomes block new envelopes. Recovery queries by hash
before optionally resending *identical* bytes; NOT_FOUND is never proof of failure.
"""
import fcntl
import json
import os
import stat
import tempfile
import time
from pathlib import Path

from stellar_sdk import Keypair, Network, TransactionEnvelope

NET = Network.TESTNET_NETWORK_PASSPHRASE


class Unresolved(RuntimeError):
    pass


class Journal:
    def __init__(self, directory):
        self.poisoned = False
        self.directory = Path(directory)
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.directory.is_symlink() or stat.S_IMODE(self.directory.stat().st_mode) != 0o700:
            raise RuntimeError("Session directory must be private (0700)")
        self.path = self.directory / "journal.json"
        fd = os.open(self.directory / "lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        self.lock = os.fdopen(fd, "w")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if self.path.exists():
                if self.path.is_symlink() or stat.S_IMODE(self.path.stat().st_mode) != 0o600:
                    raise RuntimeError("Session journal must be private (0600)")
                self.data = json.loads(self.path.read_text())
                if self.data["version"] != 1 or self.data["network"] != NET:
                    raise RuntimeError("Unsupported session")
            else:
                self.data = dict(version=1, network=NET, keys=[Keypair.random().secret for _ in range(5)],
                                 records=[], rejected=False)
                self.save()
        except Exception:
            self.lock.close()
            raise

    def close(self):
        self.lock.close()

    def save(self):
        if self.poisoned:
            raise RuntimeError("Journal durability uncertain; restart required")
        temp = None
        try:
            fd, temp = tempfile.mkstemp(dir=self.directory, prefix=".journal-")
            with os.fdopen(fd, "w") as out:
                json.dump(self.data, out)
                out.flush()
                os.fsync(out.fileno())
            os.replace(temp, self.path)
            dfd = os.open(self.directory, os.O_DIRECTORY)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
        except Exception:
            # A failed fsync/replace is ambiguous. This process must not send
            # any envelope until it is restarted and reopens the durable file.
            self.poisoned = True
            raise
        finally:
            if temp and os.path.exists(temp):
                os.unlink(temp)

    @property
    def pending(self):
        return next((r for r in self.data["records"] if r["status"] == "UNKNOWN"), None)

    def succeeded(self, label):
        return next((r for r in reversed(self.data["records"])
                     if r["action"] == label and r["status"] == "SUCCESS"), None)

    def public_receipts(self):
        return [{**{k: r[k] for k in ("action", "hash", "ledger", "status")},
                 **({"evidence": r["evidence"]} if r.get("evidence") else {})}
                for r in self.data["records"]]

    def prepare(self, envelope, label, head=None):
        if self.poisoned or self.pending:
            raise Unresolved("Previous transaction or journal durability is unresolved")
        r = dict(action=label, hash=envelope.hash_hex(), envelope=envelope.to_xdr(),
                 status="UNKNOWN", ledger=None, result_meta=None,
                 first_ledger=head.sequence if head else None,
                 first_close=head.close_time if head else None,
                 max_time=envelope.transaction.preconditions.time_bounds.max_time,
                 evidence=None)
        self.data["records"].append(r)
        self.save()
        return r

    def observe(self, rpc, record):
        try:
            got = rpc.get_transaction(record["hash"])
        except Exception:
            return False
        if getattr(got, "transaction_hash", record["hash"]) != record["hash"]:
            return False
        status = got.status.value
        evidence = None
        ledger, meta = got.ledger, got.result_meta_xdr
        if status == "NOT_FOUND":
            # A negative lookup alone is not enough. Only release the block
            # if the trusted RPC retains the ENTIRE possible inclusion window
            # from before first broadcast, and a closed ledger is past maxTime.
            # Missing history, a reset, a stale node, or missing metadata blocks.
            start, close, expires = (record.get(k) for k in
                                    ("first_ledger", "first_close", "max_time"))
            if not all(isinstance(n, int) and n > 0 for n in (start, close, expires)):
                return False
            oldest = getattr(got, "oldest_ledger", None)
            oldest_close = getattr(got, "oldest_ledger_close_time", None)
            latest = getattr(got, "latest_ledger", None)
            latest_close = getattr(got, "latest_ledger_close_time", None)
            if not all(isinstance(n, int) and n > 0 for n in
                       (oldest, oldest_close, latest, latest_close)):
                return False
            if not (oldest <= start <= latest and oldest_close <= close
                    and latest_close > expires and latest_close >= close):
                return False
            status = "EXPIRED_NOT_INCLUDED"
            ledger, meta = None, None
            evidence = dict(oldest_ledger=oldest, oldest_close=oldest_close,
                            latest_ledger=latest, latest_close=latest_close,
                            first_ledger=start, first_close=close, max_time=expires)
        elif status not in ("SUCCESS", "FAILED"):
            return False
        elif not ledger or (status == "SUCCESS" and not meta):
            return False
        # Persist the receipt before any state refresh or return-value decoding.
        previous = record.copy()
        record.update(status=status, ledger=ledger, result_meta=meta, evidence=evidence)
        try:
            self.save()
        except Exception:
            record.update(previous)
            raise
        return True

    def recover(self, rpc, *, resend=False, polls=1, delay=2):
        if self.poisoned:
            raise Unresolved("Journal durability uncertain; restart required")
        r = self.pending
        if r is None:
            return None
        if rpc.get_network().passphrase != NET:
            raise RuntimeError("Wrong network")
        if self.observe(rpc, r):
            return r
        if resend:
            # Exact signed envelope only. Never construct new sequence/auth/intent
            # while the outcome is ambiguous. The original time bounds still apply.
            env = TransactionEnvelope.from_xdr(r["envelope"], NET)
            if env.hash_hex() != r["hash"]:
                raise RuntimeError("Journal hash mismatch")
            try:
                rpc.send_transaction(env)
            except Exception:
                pass  # even transport errors are ambiguous
        for _ in range(polls):
            if delay:
                time.sleep(delay)
            if self.observe(rpc, r):
                return r
        return r
