# BACKSTOP 2.0

**[Try the interactive demo](https://breereak-art.github.io/backstop-stellar/)** · **[Watch the 68-second launch film](https://breereak-art.github.io/backstop-stellar/BACKSTOP-Launch.mp4)**

The public browser demo replays the confirmed December 24 Stellar testnet handoff. No wallet, install, or new transactions required. For fresh testnet transactions, use the local runner below.
## The scholarship that survives a sponsor swap.

A scholarship sponsor needs its cash back. A replacement can fund the same obligation without interrupting the student's entitlement. Soroban takes the incoming deposit and returns the outgoing sponsor's share atomically. The grant amount and deadline stay fixed.

**Fastest demo** — Download and extract the source, then open `index.html`. No wallet, server or installation is required for this dated replay. Follow A → B → C and inspect the testnet receipts. Choose **Run live** for a fresh transaction sequence. See [the pitch and judge guide](PITCH.md).

| 24 Dec 2026 · test XLM | A locked | B locked | C locked | Secured | Paid |
|---|---:|---:|---:|---:|---:|
| Lock and blocked exit | 1,000 | 0 | 0 | 1,000 | 0 |
| B enters | 400 | 600 | 0 | 1,000 | 0 |
| A exits | 0 | 600 | 400 | 1,000 | 0 |
| Maturity | 0 | 0 | 0 | 0 | 1,000 |

### Archived Stellar testnet receipts

- [Fund accounts · ledger 6425170](https://stellar.expert/explorer/testnet/tx/af170030b72c3da766d82fd84cfdc2688d90625c67949ce50aadb7029b5d1953)
- [Upload Wasm · ledger 6425171](https://stellar.expert/explorer/testnet/tx/ea226300e449b9f0cf7039c86be5f6275d210bf3fecdf93f0b26eed8d54836d4)
- [Lock 1,000 · ledger 6425172](https://stellar.expert/explorer/testnet/tx/3b9332332fd8f4a2c8b8314ad648ab3a24a1caac0fa0995dea4e69960486b745)
- [B replaces 600 · ledger 6425174](https://stellar.expert/explorer/testnet/tx/fea45bf86fc33706b65029d59f185deb09e5efa20bb018a5cb97c6b5b1af0032)
- [C replaces 400 · ledger 6425175](https://stellar.expert/explorer/testnet/tx/32777a316b1b1ad5abf86c49fb744c6143f7336c9aa0d054f7ae69f2cbc50bc5)
- [Claim · ledger 6425193](https://stellar.expert/explorer/testnet/tx/1b9e37a5b007b43056c332621795afaec8078e43fd08b1d49f094c8bd37b7fd3)

## Live Stellar testnet

From the repository root on a machine with Python 3.12 and internet access, run the following commands. The included contract binary matches the earlier clean Rust build. No Rust install or wallet is needed for this path.

    python -m venv .venv
    . .venv/bin/activate
    python -m pip install -r requirements.txt
    python live.py

Use Linux, macOS, or WSL on Windows (the session lock uses POSIX file locking). Open **http://127.0.0.1:8088/** using exactly this host. Use one tab. Stop other servers on that port first.

1. Click **Create & lock 1,000**. Allow time for Friendbot, four account creations, Wasm upload and deployment. A starts with 1,200 test XLM and keeps 200 available. Other wallets start at 1,200. A separate disposable account pays fees.
2. Click **Try early exit**. There is no withdrawal endpoint. Testnet RPC simulates a forbidden self-replacement. Rejection has no transaction hash. The runner checks balances again.
3. Click **Replace 600 with B**, then **Replace 400 with C** promptly. The 150-second window starts just before deployment. A recovers 1,000 and escrow stays at 1,000.
4. Watch the countdown from the latest closed ledger and click **Claim 1,000** at maturity. If the window closes early, the student can still claim from the existing sponsors. To start a fresh run, choose a new private session directory with `python live.py --session .backstop-session-next` (do not remove unresolved sessions).
5. Inspect hashes, ledger numbers and public accounts. **Read chain** queries the contract and native asset again. Values come from sequential RPC reads after confirmation. Head is the latest observed ledger, not an atomic ledger snapshot. The timer checks ledger time only. Values show whole test XLM for this fixed scenario.

One local process controls all synthetic signers. It binds to loopback, accepts only fixed actions, never asks for real keys, and uses a private **testnet-only** journal (`.backstop-session/journal.json`, directory mode 0700, file mode 0600). The generated disposable testnet seeds and signed envelopes are persisted locally in plaintext to allow the same session to resume; do not share or commit the journal, use real keys, forward the port, or expose the runner to others. Anyone with access to this local machine could operate the demo. No independent human approvals or wallet integration.

### Ambiguous transaction recovery

- Write the exact signed envelope and its hash to disk, fsync, and atomically replace the journal **before** broadcasting. An exclusive file lock prevents a second process using the same session.
- On timeout or crash, restart `python live.py` (same session). The status/read-chain action first queries the original transaction hash and records a confirmed SUCCESS or FAILED. A recovered constructor receipt restores the original contract address; the runner re-reads state and balances before allowing further writes.
- If still unknown, **Recover original transaction** may rebroadcast only the exact original signed envelope, with unchanged sequence, authorization, hash and time bounds. It polls the original hash first. It never generates a new payment or new envelope while an earlier outcome is unknown. The contract revision and due checks remain unchanged.
- RPC NOT_FOUND alone, expired history, a reset, transport errors and ambiguous rejection never establish failure. If the trusted RPC retains the entire possible inclusion window from the pre-broadcast ledger and its latest closed ledger is beyond the signed time bound, a NOT_FOUND response establishes EXPIRED_NOT_INCLUDED. Only then may a fresh, explicit action be prepared. Otherwise the session remains blocked until authoritative evidence becomes available. This relies on a correct RPC on the same ledger history, not a proof against a dishonest node. No automatic sequence rebuild, history restoration, external signer coordination, lost-journal recovery or production custody is implemented.
- Run `python -m unittest recovery_test -v` for deterministic fault tests. Run `python recovery_live_test.py` with testnet connectivity and port 8088 free for an opt-in process-crash experiment. It creates disposable testnet accounts and intentionally terminates immediately after B's actual broadcast, then restarts and verifies the same receipt before continuing.

**December 27 testnet crash proof:** [recovery trace](proof/dec27-crash-recovery.json) and [process/broadcast log](proof/dec27-crash-recovery.txt). The process died after RPC accepted B's 600 test XLM handoff; after restart the original hash resolved in [ledger 6472952](https://stellar.expert/explorer/testnet/tx/c39df98cf36fa40f46b2443ba0238cbe40e28f040e321a833fbe879f036c7e5a), with zero extra broadcasts. Escrow remained 1,000; C completed the remaining 400, then the student received 1,000 in [ledger 6472979](https://stellar.expert/explorer/testnet/tx/869660206ef04120873cfb5b4d97d61df0e2fbc4eece64015b7318ad9ff89611). Eleven deterministic tests passed, including a failed disk write, unknown outcome, exact replay, and pruned history. The read-only [expiry probe](proof/dec27-expiry.json) (`python recovery_expiry_live.py`) confirmed a deliberately never-broadcast envelope expires with the whole inclusion window retained.

The archived proofs and contract binary are unchanged. This is a local testnet demonstration, not a production security or custody guarantee.

**Proof from 24 December 2026** is in [UI responses](proof/live-ui.json) and [testnet RPC receipts](proof/live-transactions.json). Run `python verify_live.py` to compare the uploaded binary, deployment hash, contract address, archived transaction IDs, expected role addresses and balances offline. This verifies internal consistency of the saved responses. The RPC status is not independently authenticated offline. The original CLI and local evidence is preserved separately.

To automate the full live path, start a fresh runner, then use a second terminal with the virtual environment activated. These tests use testnet and take several minutes.

    pip install playwright
    playwright install chromium
    python guard_test.py
    python live_smoke.py

The live UI focuses on the sponsor handoff. The contribution scenario is available in the local replay and the separate testnet CLI.

## Run the recorded Collapse Simulator separately

Extract the archive and run from its root with Python 3.

    python -m http.server 8088 --bind 127.0.0.1

Open http://127.0.0.1:8088/local.html and try the early exit, then both replacements and the claim. Switch to the contribution path to compare. The HTML also works without a server where browsers permit local files. No wallet or external dependencies. The viewer replays actual local host snapshots with simulated authorization. It never submits transactions. See [testnet evidence](proof/testnet.txt) for separate signed runs in test XLM. No dollar peg or real money.

## Reproduce from a clean directory

Use rustup, Rust 1.94.0 and Python 3.12. Cargo.lock pins dependencies. Build the Wasm first because the integration tests embed that binary.

    rustup toolchain install 1.94.0 --profile minimal --target wasm32v1-none
    cargo +1.94.0 build --locked --release --target wasm32v1-none
    cargo +1.94.0 test --locked -- --nocapture --test-threads=1 > run.log 2>&1
    python refresh.py run.log
    sha256sum target/wasm32v1-none/release/backstop.wasm

For the optional browser check leave the server running and run the following in another terminal.

    python -m venv .venv
    . .venv/bin/activate
    pip install playwright
    playwright install chromium
    python smoke.py

For the dated testnet replay UI check, start a separate static server with `python -m http.server 8090 --bind 127.0.0.1` and run `python replay_test.py`.

The tests register the actual Wasm in the SDK host with a Stellar Asset Contract. Snapshot columns are A, B, C, donor, student, escrow, stakes A/B/C and revision. Amounts use 10^7 integer subunits per unit. Tests cover stale competing revisions, bad sizes, disabled auth, insufficient collateral, failure of the second transfer after the first succeeds, independent contracts sharing a sponsor, one remaining subunit, maturity boundaries and repeat claims.

## Optional fresh Stellar testnet run

In the same virtual environment after building Wasm, run once with access to public Friendbot and Soroban testnet RPC.

    pip install stellar-sdk==17.1.0
    python -u testnet.py

This creates disposable accounts in memory. A separate fee account funds four wallets at 1,200 test XLM each. It uploads code and creates a fresh instance with a two-minute deadline. The harness signs both sides using synthetic keys under one process, simulates again with signatures enforced and polls confirmations. Expect several minutes. A slow RPC may exceed the swap window. On timeout check the printed hash before rerunning. The script does not recover keys after exit. Never supply real keys. Testnet can reset. The archived run used staged invocations while debugging constructor authorization. The combined convenience script uses fresh accounts.

## Contract rules

* One obligation per instance. At creation sponsor and payee authorize immutable asset, face, beneficiary and Unix maturity. The full deposit moves before activation. Only use a trusted, exact-transfer Stellar asset. There is no registry authenticating asset identity.
* Before maturity, replace(old,new,n,rev) requires both sponsors. Incoming money arrives first. The old sponsor then receives exactly n. The fixed payee has consented to this rule at creation. Maximum eight concurrent stakes. Revision protects against stale swaps or payments.
* contribute(donor,release,n,rev) pays the beneficiary directly with donor authorization, then refunds the selected sponsor. Sponsor consent to this release is implicit in joining. No credited outside transfers or IOUs. Partial contributions across multiple stakes require separate calls.
* At or after maturity only the payee may claim the entire remaining amount once. Fully paid obligations have zero due. No cancellation, sponsor timeout, automatic execution, admin recovery, upgrade or withdrawal. An absent payee leaves capital locked indefinitely. Archived state may require restoration. No TTL keeper is included.
* Every write checks positive stakes, sum of stakes equal to due, due within face, and escrow balance at least due. Donations sent directly to escrow create unrecoverable surplus. Failed calls unwind both token and contract changes. No shared liquidity or automatic chain reallocation.

## Prior art and gaps

[Stellar claimable balances](https://developers.stellar.org/docs/build/guides/transactions/claimable-balances) separate sending from later collection. [Trustless Work](https://docs.trustlesswork.com/trustless-work/introduction/technology-overview/escrow-types) supports funded escrow with milestone releases. Here the demonstration focuses on replacing the party bearing a shortfall while preserving coverage and reducing the shortfall through direct beneficiary payments. This is limited research and establishes no uniqueness.

Unaudited prototype. No live wallet UI, independent signer coordination, pricing for replacement capital, issuer risk protection, identity checks, dispute handling or evidence of demand. Asset freezes, clawbacks or dishonest token contracts can invalidate coverage or prevent payment. Production use would require controls for those risks and independent review.

### Fresh verification · 25 Dec 2026

The updated runner completed a second browser-driven testnet handoff. [UI responses](proof/dec25-ui.json) and [RPC records](proof/dec25-transactions.json) correspond to this run. The dated replay and video use the December 24 run. Both use the same contract binary.
Run `python verify_live.py --dec25` to check the second archive. [Claim at ledger 6436490](https://stellar.expert/explorer/testnet/tx/1a9f88d336ce5d3437348c3e7ffea1312c7aa8b7936c3b2819fb0256de7c21a8).
