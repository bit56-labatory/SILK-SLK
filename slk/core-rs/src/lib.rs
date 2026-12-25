use sha3::{Digest, Sha3_256};

pub const USLK_PER_SLK: u128 = 100_000_000;
pub const MAX_SUPPLY_SLK: u128 = 1_000_000_000;
pub const MAX_SUPPLY_USLK: u128 = MAX_SUPPLY_SLK * USLK_PER_SLK;

pub fn quorum_threshold(total_power: u64) -> u64 {
    (total_power.saturating_mul(2) / 3).saturating_add(1)
}

pub fn max_byzantine_faults(validator_count: usize) -> usize {
    validator_count.saturating_sub(1) / 3
}

pub fn account_leaf_hash(address: &str, balance_uslk: u128) -> String {
    let mut hasher = Sha3_256::new();
    hasher.update(format!("leaf:{address}:{balance_uslk}").as_bytes());
    hasher.finalize().iter().map(|b| format!("{b:02x}")).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn four_validators_tolerate_one_fault() {
        assert_eq!(max_byzantine_faults(4), 1);
        assert_eq!(quorum_threshold(4_000_000), 2_666_667);
    }

    #[test]
    fn fixed_supply_invariant_matches_genesis() {
        assert_eq!(MAX_SUPPLY_USLK, 100_000_000_000_000_000);
    }
}
