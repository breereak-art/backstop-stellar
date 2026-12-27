"""Deterministic tests of crash-safe recovery with real signed testnet XDR."""
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from stellar_sdk import Account, Asset, Keypair, TransactionBuilder
from recovery import Journal, NET, Unresolved


def response(status, ledger=None, meta=None, **kw):
    return SimpleNamespace(status=SimpleNamespace(value=status), ledger=ledger,
                           result_meta_xdr=meta, **kw)


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "session"
        self.j = Journal(self.path)
        fee = Keypair.from_secret(self.j.data["keys"][0])
        self.env = (TransactionBuilder(Account(fee.public_key, 123), NET, 100)
                    .set_timeout(90).append_payment_op(
                        Keypair.random().public_key, Asset.native(), "1"
                    ).build())
        self.env.sign(fee)
        self.rpc = Mock()
        self.rpc.get_network.return_value.passphrase = NET

    def tearDown(self):
        self.j.close()
        self.tmp.cleanup()

    def restart(self):
        self.j.close()
        self.j = Journal(self.path)

    def test_crash_after_prepare_replays_exact_bytes(self):
        r = self.j.prepare(self.env, "replace")
        self.restart()
        self.rpc.get_transaction.side_effect = [
            response("NOT_FOUND"), response("SUCCESS", 200, "meta")]
        recovered = self.j.recover(self.rpc, resend=True, polls=1, delay=0)
        sent = self.rpc.send_transaction.call_args.args[0]
        self.assertEqual(sent.to_xdr(), self.env.to_xdr())
        self.assertEqual(sent.hash_hex(), r["hash"])
        self.assertEqual(recovered["status"], "SUCCESS")
        self.assertIsNone(self.j.pending)

    def test_accepted_lost_response_then_restart_no_broadcast(self):
        self.j.prepare(self.env, "claim")
        original_keys = self.j.data["keys"][:]
        self.rpc.get_transaction.side_effect = [
            response("NOT_FOUND"), response("NOT_FOUND"), response("SUCCESS", 200, "meta")]
        self.rpc.send_transaction.side_effect = TimeoutError
        self.j.recover(self.rpc, resend=True, polls=1, delay=0)
        self.restart()
        self.rpc.send_transaction.reset_mock()
        self.j.recover(self.rpc, resend=False, polls=0)
        self.rpc.send_transaction.assert_not_called()
        self.assertEqual(self.j.succeeded("claim")["ledger"], 200)
        self.assertEqual(self.j.data["keys"], original_keys)

    def test_unknown_blocks_new_even_after_restart(self):
        self.j.prepare(self.env, "replace")
        self.restart()
        self.rpc.get_transaction.return_value = response("NOT_FOUND")
        self.j.recover(self.rpc, resend=False, polls=0)
        self.rpc.send_transaction.assert_not_called()
        with self.assertRaises(Unresolved):
            self.j.prepare(self.env, "other")

    def test_confirmed_failure_is_not_success(self):
        self.j.prepare(self.env, "replace")
        self.rpc.get_transaction.return_value = response("FAILED", 200)
        self.j.recover(self.rpc, resend=True)
        self.rpc.send_transaction.assert_not_called()
        self.assertEqual(self.j.public_receipts()[0]["status"], "FAILED")
        self.assertIsNone(self.j.pending)
        self.assertIsNone(self.j.succeeded("replace"))

    def test_expired_not_found_with_full_history_is_resolved(self):
        expires = self.env.transaction.preconditions.time_bounds.max_time
        self.j.prepare(self.env, "replace", SimpleNamespace(sequence=100, close_time=expires-80))
        self.rpc.get_transaction.return_value = response(
            "NOT_FOUND", oldest_ledger=80, oldest_ledger_close_time=expires-180,
            latest_ledger=120, latest_ledger_close_time=expires+1)
        self.j.recover(self.rpc, resend=True, polls=0)
        self.rpc.send_transaction.assert_not_called()
        self.assertEqual(self.j.public_receipts()[0]["status"], "EXPIRED_NOT_INCLUDED")
        self.assertIsNone(self.j.pending)

    def test_expired_pruned_history_never_resolves(self):
        expires = self.env.transaction.preconditions.time_bounds.max_time
        self.j.prepare(self.env, "replace", SimpleNamespace(sequence=100, close_time=expires-80))
        self.rpc.get_transaction.return_value = response(
            "NOT_FOUND", oldest_ledger=101, oldest_ledger_close_time=expires-75,
            latest_ledger=120, latest_ledger_close_time=expires+1)
        self.j.recover(self.rpc, resend=False, polls=0)
        self.assertIsNotNone(self.j.pending)
        self.rpc.send_transaction.assert_not_called()

    def test_not_yet_expired_never_resolves(self):
        expires = self.env.transaction.preconditions.time_bounds.max_time
        self.j.prepare(self.env, "replace", SimpleNamespace(sequence=100, close_time=expires-80))
        self.rpc.get_transaction.return_value = response(
            "NOT_FOUND", oldest_ledger=80, oldest_ledger_close_time=expires-180,
            latest_ledger=120, latest_ledger_close_time=expires)
        self.j.recover(self.rpc, resend=False, polls=0)
        self.assertIsNotNone(self.j.pending)

    def test_failed_disk_write_poisoned_until_restart(self):
        with patch("recovery.os.fsync", side_effect=OSError("disk failure")):
            with self.assertRaises(OSError):
                self.j.prepare(self.env, "replace")
        self.assertTrue(self.j.poisoned)
        with self.assertRaises(Unresolved):
            self.j.recover(self.rpc, resend=True)
        self.rpc.send_transaction.assert_not_called()
        self.restart()
        self.assertIsNone(self.j.pending)

    def test_wrong_network_cannot_send(self):
        self.j.prepare(self.env, "replace")
        self.rpc.get_network.return_value.passphrase = "wrong"
        with self.assertRaises(RuntimeError):
            self.j.recover(self.rpc, resend=True)
        self.rpc.send_transaction.assert_not_called()

    def test_private_receipts_and_exclusive_lock(self):
        self.j.prepare(self.env, "replace")
        self.assertEqual(self.j.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o700)
        self.assertEqual(set(self.j.public_receipts()[0]), {"action", "hash", "ledger", "status"})
        with self.assertRaises(BlockingIOError):
            Journal(self.path)

    def test_lookup_outage_stays_unknown(self):
        self.j.prepare(self.env, "replace")
        self.rpc.get_transaction.side_effect = TimeoutError
        self.j.recover(self.rpc, resend=False, polls=0)
        self.assertIsNotNone(self.j.pending)
        self.rpc.send_transaction.assert_not_called()


if __name__ == "__main__":
    unittest.main()
