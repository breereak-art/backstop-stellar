# BACKSTOP 2.0
## The scholarship that survives a sponsor swap.

**Pitch**

A scholarship sponsor has promised tuition. Then a cash crunch hits. Who carries the risk while another sponsor steps in?

BACKSTOP gives a scholarship fund a way to change who backs an award while the student keeps the original amount and deadline. On Stellar, the incoming sponsor deposits collateral and the outgoing sponsor gets an equal refund in one Soroban transaction. Both sponsors authorize it. If either transfer fails, the whole swap rolls back.

A donation works differently. It pays the student immediately, releases equal collateral and reduces the remaining claim. A promise alone never reduces coverage.

Our first audience is scholarship funds with committed donors and uneven fundraising schedules. They still need willing replacements. The next pilot would measure how quickly a fund can recruit one and how much capital donors can release before tuition comes due.

**Judge walkthrough**

Open `index.html` from the unpacked source for the no-wallet testnet replay. Run `python live.py` after installing `requirements.txt` for a fresh handoff at http://127.0.0.1:8088/. Complete the swaps promptly within the 105-second deployment window.

| Step | A locked | B locked | C locked | Student paid | Paid + secured |
|---|---:|---:|---:|---:|---:|
| A funds | 1,000 | 0 | 0 | 0 | 1,000 |
| Exit rejected | 1,000 | 0 | 0 | 0 | 1,000 |
| B replaces 600 | 400 | 600 | 0 | 0 | 1,000 |
| C replaces 400 | 0 | 600 | 400 | 0 | 1,000 |
| Student claims | 0 | 0 | 0 | 1,000 | 1,000 |

**Stellar testnet evidence · 24 December 2026**

Contract `CDSJZO4ADPRV4J3M4SHKNSGWK3VSCPDSOHXFQPFN4GAGRRFUWZF5HXQQ`. Amounts are simulated tuition in test XLM. The exit attempt was a rejected RPC simulation of self-replacement. It generated no transaction hash.

- [Fund accounts · ledger 6425170](https://stellar.expert/explorer/testnet/tx/af170030b72c3da766d82fd84cfdc2688d90625c67949ce50aadb7029b5d1953)
- [Upload Wasm · ledger 6425171](https://stellar.expert/explorer/testnet/tx/ea226300e449b9f0cf7039c86be5f6275d210bf3fecdf93f0b26eed8d54836d4)
- [Lock 1,000 · ledger 6425172](https://stellar.expert/explorer/testnet/tx/3b9332332fd8f4a2c8b8314ad648ab3a24a1caac0fa0995dea4e69960486b745)
- [B replaces 600 · ledger 6425174](https://stellar.expert/explorer/testnet/tx/fea45bf86fc33706b65029d59f185deb09e5efa20bb018a5cb97c6b5b1af0032)
- [C replaces 400 · ledger 6425175](https://stellar.expert/explorer/testnet/tx/32777a316b1b1ad5abf86c49fb744c6143f7336c9aa0d054f7ae69f2cbc50bc5)
- [Claim · ledger 6425193](https://stellar.expert/explorer/testnet/tx/1b9e37a5b007b43056c332621795afaec8078e43fd08b1d49f094c8bd37b7fd3)

**Scope**

One local process controls four disposable signing keys. Independent human wallet coordination, sponsor matching, audit and market validation remain open. No real money. The contribution scenario has separate CLI evidence. The video replays dated testnet snapshots and skips the real wait to maturity. Testnet can reset. The archive includes original RPC responses and an offline verifier.
