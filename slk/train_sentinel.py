import hashlib
import json
import math
import random
import time
from pathlib import Path
from typing import Dict, List, Tuple

FEATURE_NAMES = [
    "drain_ratio",
    "usd_to_tier_cap_ratio",
    "is_unverified_tier0",
    "is_fresh_wallet",
    "missing_iso20022",
    "missing_travel_rule",
    "tx_velocity_1m",
    "adversarial_payload_flag",
]

def _gini(labels: List[int]) -> float:
    n = len(labels)
    if n == 0:
        return 0.0
    p1 = sum(labels) / n
    p0 = 1.0 - p1
    return 1.0 - (p0 * p0 + p1 * p1)

def _build_cart_tree(
    X: List[List[float]], y: List[int], depth: int, max_depth: int, rng: random.Random
) -> dict:
    n = len(y)
    prob1 = round(sum(y) / n, 6) if n > 0 else 0.0
    if depth >= max_depth or n < 12 or prob1 in (0.0, 1.0):
        return {"leaf": True, "prob": prob1}

    num_features = len(X[0])
    feat_subset = rng.sample(range(num_features), k=max(3, int(math.sqrt(num_features)) + 1))

    best_gain = 0.0
    best_split = None
    parent_gini = _gini(y)

    for f_idx in feat_subset:
        col_vals = sorted(set(row[f_idx] for row in X))
        if len(col_vals) <= 1:
            continue
        step = max(1, len(col_vals) // 16)
        thresholds = [
            (col_vals[i] + col_vals[i + 1]) / 2.0
            for i in range(0, len(col_vals) - 1, step)
        ]
        for thresh in thresholds:
            left_y = [y[i] for i in range(n) if X[i][f_idx] <= thresh]
            right_y = [y[i] for i in range(n) if X[i][f_idx] > thresh]
            if len(left_y) < 4 or len(right_y) < 4:
                continue
            w_gini = (len(left_y) / n) * _gini(left_y) + (len(right_y) / n) * _gini(right_y)
            gain = parent_gini - w_gini
            if gain > best_gain:
                best_gain = gain
                best_split = (f_idx, round(thresh, 6))

    if best_split is None:
        return {"leaf": True, "prob": prob1}

    f_idx, thresh = best_split
    left_X, left_y, right_X, right_y = [], [], [], []
    for i in range(n):
        if X[i][f_idx] <= thresh:
            left_X.append(X[i])
            left_y.append(y[i])
        else:
            right_X.append(X[i])
            right_y.append(y[i])

    return {
        "leaf": False,
        "feature": f_idx,
        "threshold": thresh,
        "left": _build_cart_tree(left_X, left_y, depth + 1, max_depth, rng),
        "right": _build_cart_tree(right_X, right_y, depth + 1, max_depth, rng),
    }

def _build_iso_tree(
    X: List[List[float]], depth: int, max_depth: int, rng: random.Random
) -> dict:
    n = len(X)
    if depth >= max_depth or n <= 1:
        return {"leaf": True, "size": n}

    f_idx = rng.randrange(len(X[0]))
    col = [row[f_idx] for row in X]
    lo, hi = min(col), max(col)
    if hi - lo < 1e-9:
        return {"leaf": True, "size": n}

    split_val = round(rng.uniform(lo, hi), 6)
    left_X = [row for row in X if row[f_idx] < split_val]
    right_X = [row for row in X if row[f_idx] >= split_val]
    return {
        "leaf": False,
        "feature": f_idx,
        "threshold": split_val,
        "left": _build_iso_tree(left_X, depth + 1, max_depth, rng),
        "right": _build_iso_tree(right_X, depth + 1, max_depth, rng),
    }
def generate_synthetic_dataset(seed: int = 20261220) -> Tuple[List[List[float]], List[int]]:
    rng = random.Random(seed)
    X, y = [], []

    # 10,000 Clean Transactions (Retail micro-payments, payroll, ISO 20022 bank settlements)
    for _ in range(10_000):
        tier = rng.choices([0, 1, 2], weights=[0.45, 0.35, 0.20])[0]
        if tier == 0:
            usd = rng.uniform(1.0, 42.0)
            cap_ratio = usd / 50.0
            drain = rng.uniform(0.01, 0.45)
            fresh = 1 if rng.random() < 0.15 else 0
            miss_iso = 0
            miss_tr = 0
        elif tier == 1:
            usd = rng.uniform(20.0, 4500.0)
            cap_ratio = usd / 10000.0
            drain = rng.uniform(0.01, 0.55)
            fresh = 1 if rng.random() < 0.08 else 0
            miss_iso = 0
            miss_tr = 0
        else:
            usd = rng.uniform(5000.0, 250000.0)
            cap_ratio = rng.uniform(0.001, 0.05)
            drain = rng.uniform(0.01, 0.35)
            fresh = 0
            miss_iso = 0
            miss_tr = 0

        vel = rng.choices([1, 2, 3], weights=[0.80, 0.15, 0.05])[0]
        X.append([
            round(drain, 4),
            round(cap_ratio, 4),
            1 if tier == 0 else 0,
            fresh,
            miss_iso,
            miss_tr,
            float(vel),
            0.0,
        ])
        y.append(0)

    # 2,000 Adversarial Transactions (Wallet drainers, structuring, botnet bursts, exploit payloads)
    for _ in range(2_000):
        attack_kind = rng.choice(["drain", "structuring", "exploit_payload", "botnet_burst"])
        if attack_kind == "drain":
            row = [
                round(rng.uniform(0.91, 1.0), 4),
                round(rng.uniform(0.75, 0.99), 4),
                1,
                1,
                0,
                0,
                float(rng.randint(1, 4)),
                0.0,
            ]
        elif attack_kind == "structuring":
            row = [
                round(rng.uniform(0.60, 0.95), 4),
                round(rng.uniform(0.96, 1.0), 4),
                1,
                1,
                0,
                0,
                float(rng.randint(5, 14)),
                0.0,
            ]
        elif attack_kind == "exploit_payload":
            row = [
                round(rng.uniform(0.40, 1.0), 4),
                round(rng.uniform(0.10, 0.98), 4),
                rng.choice([0, 1]),
                rng.choice([0, 1]),
                rng.choice([0, 1]),
                0,
                float(rng.randint(1, 10)),
                1.0,
            ]
        else:  # botnet_burst
            row = [
                round(rng.uniform(0.70, 0.99), 4),
                round(rng.uniform(0.80, 0.99), 4),
                1,
                1,
                1 if rng.random() < 0.4 else 0,
                0,
                float(rng.randint(8, 25)),
                0.0,
            ]
        X.append(row)
        y.append(1)

    combined = list(zip(X, y))
    rng.shuffle(combined)
    X_shuf, y_shuf = zip(*combined)
    return list(X_shuf), list(y_shuf)

def _eval_cart(tree: dict, row: List[float]) -> float:
    while not tree["leaf"]:
        tree = tree["left"] if row[tree["feature"]] <= tree["threshold"] else tree["right"]
    return tree["prob"]

def _eval_iso_depth(tree: dict, row: List[float], depth: int = 0) -> float:
    if tree["leaf"]:
        n = tree["size"]
        if n <= 1:
            return float(depth)
        c = 2.0 * (math.log(n - 1) + 0.5772156649) - (2.0 * (n - 1) / n)
        return float(depth) + c
    branch = tree["left"] if row[tree["feature"]] < tree["threshold"] else tree["right"]
    return _eval_iso_depth(branch, row, depth + 1)

if __name__ == "__main__":
    t0 = time.perf_counter()
    print("=== Silk (SLK) AI Mempool Sentinel Training Pipeline ===")
    X, y = generate_synthetic_dataset()
    split_idx = int(len(X) * 0.8)
    X_train, y_train = X[:split_idx], y[:split_idx]
    X_test, y_test = X[split_idx:], y[split_idx:]
    print(f"Dataset ready: {len(X_train)} train / {len(X_test)} test transactions")

    rng = random.Random(42)
    n_rf_trees = 15
    rf_trees = []
    for _ in range(n_rf_trees):
        idxs = [rng.randrange(len(X_train)) for _ in range(len(X_train))]
        bx = [X_train[i] for i in idxs]
        by = [y_train[i] for i in idxs]
        rf_trees.append(_build_cart_tree(bx, by, depth=0, max_depth=6, rng=rng))

    clean_train = [X_train[i] for i in range(len(X_train)) if y_train[i] == 0]
    n_iso_trees = 20
    iso_sample_size = 256
    iso_max_depth = int(math.ceil(math.log2(iso_sample_size)))
    iso_trees = []
    for _ in range(n_iso_trees):
        sample = rng.sample(clean_train, k=iso_sample_size)
        iso_trees.append(_build_iso_tree(sample, depth=0, max_depth=iso_max_depth, rng=rng))

    c_norm = 2.0 * (math.log(iso_sample_size - 1) + 0.5772156649) - (
        2.0 * (iso_sample_size - 1) / iso_sample_size
    )

    def predict_score(row: List[float]) -> float:
        rf_prob = sum(_eval_cart(t, row) for t in rf_trees) / len(rf_trees)
        avg_depth = sum(_eval_iso_depth(t, row) for t in iso_trees) / len(iso_trees)
        iso_anom = 2.0 ** (-avg_depth / c_norm)
        # Normalize isolation anomaly [0.45..0.75] -> [0.0..1.0]
        iso_scaled = max(0.0, min(1.0, (iso_anom - 0.45) / 0.30))
        combined = 0.80 * rf_prob + 0.20 * iso_scaled
        return round(min(1.0, max(0.0, combined)), 4)

    # Evaluate accuracy & sub-millisecond latency on test set
    tp = tn = fp = fn = 0
    t_inf_start = time.perf_counter()
    for row, label in zip(X_test, y_test):
        pred = 1 if predict_score(row) >= 0.85 else 0
        if pred == 1 and label == 1:
            tp += 1
        elif pred == 0 and label == 0:
            tn += 1
        elif pred == 1 and label == 0:
            fp += 1
        else:
            fn += 1
    avg_latency_ms = ((time.perf_counter() - t_inf_start) / len(X_test)) * 1000.0

    accuracy = ((tp + tn) / len(X_test)) * 100.0
    fpr = (fp / max(1, fp + tn)) * 100.0
    recall = (tp / max(1, tp + fn)) * 100.0

    model_artifact = {
        "model_id": "silk-sentinel-ensemble-v1",
        "architecture": "Deterministic RandomForest (15) + IsolationForest (20)",
        "feature_names": FEATURE_NAMES,
        "rf_weight": 0.80,
        "iso_weight": 0.20,
        "iso_c_norm": round(c_norm, 6),
        "quarantine_threshold": 0.85,
        "metrics": {
            "test_accuracy_pct": round(accuracy, 2),
            "attack_recall_pct": round(recall, 2),
            "false_positive_rate_pct": round(fpr, 3),
            "avg_inference_latency_ms": round(avg_latency_ms, 4),
        },
        "rf_trees": rf_trees,
        "iso_trees": iso_trees,
    }

    models_dir = Path(__file__).resolve().parent / "models"
    models_dir.mkdir(parents=True, exist_ok=True)
    model_path = models_dir / "silk_sentinel_v1.json"

    serialized = json.dumps(model_artifact, sort_keys=True, indent=2)
    model_hash = hashlib.sha3_256(serialized.encode("utf-8")).hexdigest()
    model_path.write_text(serialized + "\n", encoding="utf-8")

    elapsed = time.perf_counter() - t0
    print(f"Training completed in {elapsed:.2f}s")
    print(f"Test Accuracy: {accuracy:.2f}% | Attack Recall: {recall:.2f}% | False Positive Rate: {fpr:.3f}%")
    print(f"Avg Inference Latency: {avg_latency_ms:.4f} ms/tx")
    print(f"Saved Model: {model_path}")
    print(f"Consensus SHA3-256 Model Hash: {model_hash}")
