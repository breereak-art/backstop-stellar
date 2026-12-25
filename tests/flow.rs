use backstop::BackstopClient;
use soroban_sdk::{
    testutils::{Address as _, Ledger},
    token, Address, Env,
};
const WASM: &[u8] = include_bytes!("../target/wasm32v1-none/release/backstop.wasm");
const U: i128 = 10_000_000;
struct Case {
    e: Env,
    asset: Address,
    a: Address,
    b: Address,
    c: Address,
    p: Address,
    d: Address,
    id: Address,
}
impl Case {
    fn new() -> Self {
        let e = Env::default();
        e.mock_all_auths_allowing_non_root_auth();
        let [admin, a, b, c, p, d] = core::array::from_fn(|_| Address::generate(&e));
        let sac = e.register_stellar_asset_contract_v2(admin);
        sac.issuer()
            .set_flag(soroban_sdk::testutils::IssuerFlags::RevocableFlag);
        let asset = sac.address();
        let issuer = token::StellarAssetClient::new(&e, &asset);
        for x in [&a, &b, &c, &d] {
            issuer.mint(x, &(1000 * U));
        }
        let id = e.register(WASM, (&asset, &p, &a, 1000 * U, 100u64));
        Self {
            e,
            asset,
            a,
            b,
            c,
            p,
            d,
            id,
        }
    }
    fn client(&self) -> BackstopClient<'_> {
        BackstopClient::new(&self.e, &self.id)
    }
    fn snap(&self) -> [i128; 10] {
        let t = self.client().state();
        let token = token::Client::new(&self.e, &self.asset);
        let [a, b, c, d, p, v] =
            [&self.a, &self.b, &self.c, &self.d, &self.p, &self.id].map(|x| token.balance(x));
        let [x, y, z] = [&self.a, &self.b, &self.c].map(|x| t.stakes.get(x.clone()).unwrap_or(0));
        assert_eq!(a + b + c + d + p + v, 4000 * U);
        assert_eq!(p + v, t.face);
        assert_eq!(v, t.due);
        assert_eq!(v, x + y + z);
        [a, b, c, d, p, v, x, y, z, t.revision.into()]
    }
}
#[test]
fn full_handoff_and_claim() {
    let f = Case::new();
    let q = f.client();
    let start = f.snap();
    assert!(q.try_claim().is_err());
    assert!(q.try_replace(&f.a, &f.a, &(1000 * U), &0).is_err());
    assert_eq!(start, f.snap());
    q.replace(&f.a, &f.b, &(600 * U), &0);
    assert_eq!(f.e.auths().len(), 2);
    let middle = f.snap();
    assert_eq!(middle[0], 600 * U);
    assert!(q.try_replace(&f.a, &f.c, &(400 * U), &0).is_err());
    assert_eq!(middle, f.snap());
    q.replace(&f.a, &f.c, &(400 * U), &1);
    let done = f.snap();
    assert_eq!(done[0], 1000 * U);
    f.e.ledger().set_timestamp(100);
    assert!(q.try_contribute(&f.d, &f.b, &1, &2).is_err());
    assert!(q.try_replace(&f.b, &f.a, &1, &2).is_err());
    q.claim();
    let paid = f.snap();
    assert_eq!(paid[4], 1000 * U);
    assert!(q.try_claim().is_err());
    assert_eq!(paid, f.snap());
    println!("handoff={:?}", [start, start, middle, done, paid]);
}
#[test]
fn direct_contribution_and_race() {
    let f = Case::new();
    let q = f.client();
    let start = f.snap();
    q.contribute(&f.d, &f.a, &(250 * U), &0);
    let paid = f.snap();
    assert_eq!(paid[4], 250 * U);
    assert_eq!(paid[0], 250 * U);
    assert!(q.try_replace(&f.a, &f.b, &(600 * U), &0).is_err());
    q.replace(&f.a, &f.b, &(600 * U), &1);
    let mid = f.snap();
    assert!(q.try_contribute(&f.d, &f.a, &(151 * U), &2).is_err());
    q.replace(&f.a, &f.c, &(150 * U), &2);
    let out = f.snap();
    f.e.ledger().set_timestamp(105);
    q.claim();
    println!("contribution={:?}", [start, paid, mid, out, f.snap()]);
}
#[test]
fn rollback_bad_inputs_and_auth() {
    let f = Case::new();
    let q = f.client();
    let start = f.snap();
    for n in [0, -1, i128::MAX, 1000 * U + 1] {
        assert!(q.try_replace(&f.a, &f.b, &n, &0).is_err());
        assert!(q.try_contribute(&f.d, &f.a, &n, &0).is_err());
    }
    let broke = Address::generate(&f.e);
    assert!(q.try_replace(&f.a, &broke, &U, &0).is_err());
    assert!(q.try_contribute(&f.p, &f.a, &U, &0).is_err());
    assert_eq!(start, f.snap());
    f.e.set_auths(&[]);
    assert!(q.try_replace(&f.a, &f.b, &U, &0).is_err());
    assert!(q.try_contribute(&f.d, &f.a, &U, &0).is_err());
    f.e.ledger().set_timestamp(100);
    assert!(q.try_claim().is_err());
    assert_eq!(start, f.snap());
}
#[test]
fn concurrent_obligations() {
    let f = Case::new();
    let q = f.client();
    let other = f.e.register(WASM, (&f.asset, &f.p, &f.b, 900 * U, 200u64));
    let r = BackstopClient::new(&f.e, &other);
    assert!(q.try_replace(&f.a, &f.b, &(101 * U), &0).is_err());
    q.replace(&f.a, &f.b, &(100 * U), &0);
    f.e.ledger().set_timestamp(100);
    q.claim();
    assert_eq!(r.state().due, 900 * U);
    assert_eq!(token::Client::new(&f.e, &f.asset).balance(&other), 900 * U);
    assert!(r.try_claim().is_err());
}
#[test]
fn last_stroop() {
    let f = Case::new();
    let q = f.client();
    q.contribute(&f.d, &f.a, &(1000 * U - 1), &0);
    assert_eq!(f.snap()[5], 1);
    q.contribute(&f.d, &f.a, &1, &1);
    assert_eq!(f.snap()[5], 0);
    f.e.ledger().set_timestamp(101);
    assert!(q.try_claim().is_err());
}

#[test]
fn second_leg_failure_reverts_first_transfer() {
    let f = Case::new();
    let q = f.client();
    let issuer = token::StellarAssetClient::new(&f.e, &f.asset);
    issuer.set_authorized(&f.a, &false);
    let start = f.snap();
    assert!(q.try_replace(&f.a, &f.b, &U, &0).is_err());
    assert_eq!(start, f.snap());
    assert!(q.try_contribute(&f.d, &f.a, &U, &0).is_err());
    assert_eq!(start, f.snap());
}
