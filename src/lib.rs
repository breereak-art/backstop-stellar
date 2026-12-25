#![no_std]
use soroban_sdk::{contract, contractimpl, contracttype, token::Client, Address, Env, Map};
#[contracttype]
#[derive(Clone)]
pub struct Terms {
    pub asset: Address,
    pub payee: Address,
    pub maturity: u64,
    pub face: i128,
    pub due: i128,
    pub stakes: Map<Address, i128>,
    pub revision: u32,
}
#[contract]
pub struct Backstop;
fn save(e: &Env, t: &Terms) {
    let mut sum = 0i128;
    for (_, v) in t.stakes.iter() {
        assert!(v > 0);
        sum = sum.checked_add(v).unwrap();
    }
    assert!(sum == t.due && t.due >= 0 && t.due <= t.face);
    assert!(Client::new(e, &t.asset).balance(&e.current_contract_address()) >= sum);
    e.storage().instance().set(&0u32, t);
}
fn debit(e: &Env, old: &Address, n: i128, rev: u32) -> Terms {
    let mut t = Backstop::state(e.clone());
    assert!(rev == t.revision && e.ledger().timestamp() < t.maturity && n > 0);
    let v = t.stakes.get(old.clone()).unwrap();
    assert!(v >= n);
    if v == n {
        t.stakes.remove(old.clone());
    } else {
        t.stakes.set(old.clone(), v - n);
    }
    t.revision += 1;
    t
}
#[contractimpl]
impl Backstop {
    pub fn __constructor(
        e: Env,
        asset: Address,
        payee: Address,
        sponsor: Address,
        face: i128,
        maturity: u64,
    ) {
        let here = e.current_contract_address();
        assert!(
            face > 0
                && maturity > e.ledger().timestamp()
                && sponsor != payee
                && payee != here
                && sponsor != here
        );
        sponsor.require_auth();
        payee.require_auth();
        Client::new(&e, &asset).transfer(&sponsor, &here, &face);
        let mut stakes = Map::new(&e);
        stakes.set(sponsor, face);
        save(
            &e,
            &Terms {
                asset,
                payee,
                face,
                due: face,
                maturity,
                stakes,
                revision: 0,
            },
        );
    }
    pub fn state(e: Env) -> Terms {
        e.storage().instance().get(&0u32).unwrap()
    }
    pub fn replace(e: Env, old: Address, new: Address, n: i128, rev: u32) {
        let mut t = debit(&e, &old, n, rev);
        let here = e.current_contract_address();
        assert!(new != old && new != here && new != t.payee);
        old.require_auth();
        new.require_auth();
        let value = t.stakes.get(new.clone()).unwrap_or(0);
        t.stakes.set(new.clone(), value + n);
        assert!(t.stakes.len() <= 8);
        let c = Client::new(&e, &t.asset);
        c.transfer(&new, &here, &n);
        c.transfer(&here, &old, &n);
        save(&e, &t);
    }
    pub fn contribute(e: Env, donor: Address, release: Address, n: i128, rev: u32) {
        let mut t = debit(&e, &release, n, rev);
        let here = e.current_contract_address();
        assert!(donor != t.payee && donor != here);
        donor.require_auth();
        let c = Client::new(&e, &t.asset);
        c.transfer(&donor, &t.payee, &n);
        c.transfer(&here, &release, &n);
        t.due -= n;
        save(&e, &t);
    }
    pub fn claim(e: Env) {
        let mut t = Self::state(e.clone());
        assert!(e.ledger().timestamp() >= t.maturity && t.due > 0);
        t.payee.require_auth();
        Client::new(&e, &t.asset).transfer(&e.current_contract_address(), &t.payee, &t.due);
        t.stakes = Map::new(&e);
        t.due = 0;
        t.revision += 1;
        save(&e, &t);
    }
}
