use std::collections::BTreeMap;

use ed25519_dalek::{Signature as EdSignature, Verifier as EdVerifier, VerifyingKey as EdVerifyingKey};
use ml_dsa::{
    signature::Verifier as _, EncodedVerifyingKey, MlDsa65, Signature as MlSignature,
    VerifyingKey as MlVerifyingKey,
};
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

fn sha3_hex(bytes: &[u8]) -> String {
    let mut hasher = Sha3_256::new();
    hasher.update(bytes);
    hasher.finalize().iter().map(|b| format!("{b:02x}")).collect()
}

pub fn account_leaf_hash(address: &str, balance_uslk: u128) -> String {
    sha3_hex(format!("leaf:{address}:{balance_uslk}").as_bytes())
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum BranchSide {
    Left,
    Right,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ProofStep {
    pub position: BranchSide,
    pub hash: String,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct AccountMerkleProof {
    pub address: String,
    pub balance_uslk: u128,
    pub leaf: String,
    pub merkle_root: String,
    pub branch: Vec<ProofStep>,
    pub leaf_count: usize,
}

pub fn build_account_merkle_proof(
    balances: &BTreeMap<String, u128>,
    target_address: &str,
) -> Option<AccountMerkleProof> {
    let &target_balance = balances.get(target_address)?;
    let sorted: Vec<(&String, &u128)> = balances.iter().collect();
    let mut idx = sorted.iter().position(|(addr, _)| addr.as_str() == target_address)?;
    let mut level: Vec<String> = sorted
        .iter()
        .map(|(addr, bal)| account_leaf_hash(addr, **bal))
        .collect();
    let target_leaf = level[idx].clone();
    let mut branch = Vec::new();

    while level.len() > 1 {
        if level.len() % 2 == 1 {
            let last = level[level.len() - 1].clone();
            level.push(last);
        }
        let mut next_level = Vec::with_capacity(level.len() / 2);
        for i in (0..level.len()).step_by(2) {
            let left = &level[i];
            let right = &level[i + 1];
            if i == idx || i + 1 == idx {
                if idx % 2 == 0 {
                    branch.push(ProofStep {
                        position: BranchSide::Right,
                        hash: right.clone(),
                    });
                } else {
                    branch.push(ProofStep {
                        position: BranchSide::Left,
                        hash: left.clone(),
                    });
                }
            }
            next_level.push(sha3_hex(format!("node:{left}:{right}").as_bytes()));
        }
        idx /= 2;
        level = next_level;
    }

    Some(AccountMerkleProof {
        address: target_address.to_string(),
        balance_uslk: target_balance,
        leaf: target_leaf,
        merkle_root: level[0].clone(),
        branch,
        leaf_count: sorted.len(),
    })
}

pub fn verify_account_proof(proof: &AccountMerkleProof) -> bool {
    let mut cur = account_leaf_hash(&proof.address, proof.balance_uslk);
    if cur != proof.leaf {
        return false;
    }
    for step in &proof.branch {
        cur = match step.position {
            BranchSide::Right => sha3_hex(format!("node:{cur}:{}", step.hash).as_bytes()),
            BranchSide::Left => sha3_hex(format!("node:{}:{cur}", step.hash).as_bytes()),
        };
    }
    cur == proof.merkle_root
}

pub fn verify_hybrid_signature(
    message: &[u8],
    ed25519_pubkey: &[u8; 32],
    ed25519_sig: &[u8; 64],
    ml_dsa_65_pubkey: &[u8],
    ml_dsa_65_sig: &[u8],
) -> bool {
    let Ok(ed_vk) = EdVerifyingKey::from_bytes(ed25519_pubkey) else {
        return false;
    };
    let ed_sig = EdSignature::from_bytes(ed25519_sig);
    if ed_vk.verify(message, &ed_sig).is_err() {
        return false;
    }

    let Ok(enc_pk) = EncodedVerifyingKey::<MlDsa65>::try_from(ml_dsa_65_pubkey) else {
        return false;
    };
    let ml_vk = MlVerifyingKey::<MlDsa65>::decode(&enc_pk);
    let Ok(ml_sig) = MlSignature::<MlDsa65>::try_from(ml_dsa_65_sig) else {
        return false;
    };
    ml_vk.verify(message, &ml_sig).is_ok()
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum VoteError {
    UnknownValidator,
    PowerMismatch,
    SafetyConflict { height: u64 },
}

pub struct BftRoundTracker {
    validators: BTreeMap<String, u64>,
    votes_by_block: BTreeMap<String, BTreeMap<String, u64>>,
    finalized_heights: BTreeMap<u64, String>,
}

impl BftRoundTracker {
    pub fn new(validators: BTreeMap<String, u64>) -> Self {
        Self {
            validators,
            votes_by_block: BTreeMap::new(),
            finalized_heights: BTreeMap::new(),
        }
    }

    pub fn total_power(&self) -> u64 {
        self.validators.values().copied().sum()
    }

    pub fn record_vote(
        &mut self,
        height: u64,
        block_hash: &str,
        validator_address: &str,
        voting_power: u64,
    ) -> Result<bool, VoteError> {
        let Some(&expected) = self.validators.get(validator_address) else {
            return Err(VoteError::UnknownValidator);
        };
        if voting_power != expected {
            return Err(VoteError::PowerMismatch);
        }
        let bucket = self
            .votes_by_block
            .entry(block_hash.to_string())
            .or_default();
        bucket.insert(validator_address.to_string(), voting_power);
        let tally: u64 = bucket.values().copied().sum();
        if tally >= quorum_threshold(self.total_power()) {
            if let Some(existing) = self.finalized_heights.get(&height) {
                if existing != block_hash {
                    return Err(VoteError::SafetyConflict { height });
                }
            }
            self.finalized_heights.insert(height, block_hash.to_string());
            return Ok(true);
        }
        Ok(false)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn merkle_proof_roundtrip_and_tamper_detection() {
        let mut state = BTreeMap::new();
        state.insert("silk1alice".to_string(), 500 * USLK_PER_SLK);
        state.insert("silk1bob".to_string(), 250 * USLK_PER_SLK);
        state.insert("silk1carol".to_string(), 100 * USLK_PER_SLK);

        let proof = build_account_merkle_proof(&state, "silk1bob").expect("proof exists");
        assert!(verify_account_proof(&proof));

        let mut tampered = proof.clone();
        tampered.balance_uslk += 1;
        assert!(!verify_account_proof(&tampered));
    }

    #[test]
    fn bft_tracker_finalizes_on_three_of_four_and_blocks_conflict() {
        let mut vals = BTreeMap::new();
        for i in 1..=4 {
            vals.insert(format!("silk1val{i}"), 1_000_000);
        }
        let mut tracker = BftRoundTracker::new(vals);
        assert_eq!(max_byzantine_faults(4), 1);
        assert!(!tracker.record_vote(1, "hash_a", "silk1val1", 1_000_000).unwrap());
        assert!(!tracker.record_vote(1, "hash_a", "silk1val2", 1_000_000).unwrap());
        assert!(tracker.record_vote(1, "hash_a", "silk1val3", 1_000_000).unwrap());

        let conflict = ["silk1val1", "silk1val2", "silk1val4"]
            .into_iter()
            .map(|v| tracker.record_vote(1, "hash_b", v, 1_000_000))
            .last()
            .unwrap();
        assert_eq!(conflict, Err(VoteError::SafetyConflict { height: 1 }));
    }

    #[test]
    fn fixed_supply_invariant_matches_genesis() {
        assert_eq!(MAX_SUPPLY_USLK, 100_000_000_000_000_000);
    }
}
