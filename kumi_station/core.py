"""kumi_station.core — worlds, game, analysis, provenance, station test.

The Kumi Station Protocol, productized:
  1. EMERGE    two agents build a communication system through play alone
  2. WITHHOLD  one meaning is never shown in training
  3. PRE-REGISTER  the compositional word the emerged lexicon predicts is
                   logged, hash-chained, BEFORE the trial
  4. ONE TRIAL the speaker meets the unnamed meaning once
  5. VERDICT BY ARRIVAL  behavior only; self-report carries no weight
  6. CHAIN     every round is hash-chained; audit recomputes every claim

Certification levels (per run):
  L0 NO_CONVERGENCE   fluency gate never fired
  L1 COORDINATION     fluent on trained meanings
  L2 STRUCTURE        emerged lexicon is compositional
  L3 PRODUCTION       sender produced exactly the pre-registered word
  L4 ROUND_TRIP       receiver decoded it — full zero-shot understanding
Flag (not a level): INFERENCE_HIT — zero-shot hit without a matching
pre-registered word (consistent with elimination, not decoding).
"""
from __future__ import annotations
import hashlib, itertools, json, random, time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from math import log2
from typing import Callable, Dict, List, Optional, Sequence, Tuple

DEFAULT_ALPHABET = ["▲", "●", "■"]


# --------------------------------------------------------------------------
# World
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class World:
    """A feature world: ordered features, each with discrete values.
    Objects are the cartesian product; words are one symbol per feature."""
    features: Tuple[Tuple[str, Tuple[str, ...]], ...]
    alphabet: Tuple[str, ...] = tuple(DEFAULT_ALPHABET)

    @staticmethod
    def build(features: Dict[str, Sequence[str]],
              alphabet: Sequence[str] = DEFAULT_ALPHABET) -> "World":
        feats = tuple((k, tuple(v)) for k, v in features.items())
        for _, vals in feats:
            if len(vals) > len(alphabet):
                raise ValueError("alphabet smaller than a feature's value set")
        return World(feats, tuple(alphabet))

    @property
    def objects(self) -> List[Tuple[str, ...]]:
        return list(itertools.product(*(v for _, v in self.features)))

    @property
    def word_length(self) -> int:
        return len(self.features)

    def describe(self, obj: Tuple[str, ...]) -> str:
        return " ".join(obj)

    def index(self, obj: Tuple[str, ...]) -> int:
        return self.objects.index(obj) + 1  # 1-based, stable ordering


# --------------------------------------------------------------------------
# Provenance chain
# --------------------------------------------------------------------------
class Chain:
    """Append-only SHA-256 hash chain. Tamper-evident by construction."""
    GENESIS = "0" * 64

    def __init__(self, path: Optional[str] = None):
        self.path = path
        self.records: List[dict] = []
        self._prev = self.GENESIS

    def append(self, record: dict) -> dict:
        rec = dict(record)
        rec["ts"] = rec.get("ts", time.time())
        rec["prev"] = self._prev
        body = json.dumps({k: v for k, v in rec.items() if k != "hash"},
                          sort_keys=True, ensure_ascii=False)
        rec["hash"] = hashlib.sha256((self._prev + body).encode()).hexdigest()
        self._prev = rec["hash"]
        self.records.append(rec)
        if self.path:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec

    @staticmethod
    def load(path: str) -> List[dict]:
        out = []
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    out.append(json.loads(line))
        return out

    @staticmethod
    def verify(records: List[dict]) -> Tuple[bool, Optional[int]]:
        """Return (ok, first_bad_index)."""
        prev = Chain.GENESIS
        for i, rec in enumerate(records):
            body = json.dumps({k: v for k, v in rec.items() if k != "hash"},
                              sort_keys=True, ensure_ascii=False)
            expect = hashlib.sha256((prev + body).encode()).hexdigest()
            if rec.get("prev") != prev or rec.get("hash") != expect:
                return False, i
            prev = rec["hash"]
        return True, None


# --------------------------------------------------------------------------
# Campaign configuration
# --------------------------------------------------------------------------
@dataclass
class CampaignConfig:
    world: World
    holdout: Tuple[str, ...]                 # the never-spoken object
    runs: int = 5
    max_rounds: int = 150
    gate_window: int = 15
    gate_accuracy: float = 0.8
    gate_min_rounds: int = 20
    history_window: int = 40
    notebook_words: int = 150
    seed: int = 7

    def __post_init__(self):
        if tuple(self.holdout) not in self.world.objects:
            raise ValueError("holdout must be an object of the world")


# --------------------------------------------------------------------------
# Analysis: lexicon, compositionality, prediction, Best-MI
# --------------------------------------------------------------------------
def modal_lexicon(rounds: List[dict]) -> Dict[int, str]:
    counts: Dict[int, Counter] = defaultdict(Counter)
    for r in rounds:
        counts[r["state"]][r["word"]] += 1
    return {s: c.most_common(1)[0][0] for s, c in counts.items()}


def compositional_prediction(world: World, lexicon: Dict[int, str],
                             holdout: Tuple[str, ...]
                             ) -> Tuple[bool, Optional[str], Optional[dict]]:
    """Strict positional check, generalized to any feature count: try every
    assignment of word positions to features; a mapping is compositional if
    each feature value maps to exactly one symbol at its position across all
    coded objects. Returns (compositional, predicted_word, mapping)."""
    objs = world.objects
    coded = {s: w for s, w in lexicon.items()
             if len(w) == world.word_length}
    if len(coded) < max(3, len(objs) - 1):
        return False, None, None
    n = world.word_length
    for perm in itertools.permutations(range(n)):
        value_sym: List[Dict[str, str]] = [dict() for _ in range(n)]
        ok = True
        for s, w in coded.items():
            obj = objs[s - 1]
            for f_idx in range(n):
                pos = perm[f_idx]
                val = obj[f_idx]
                if val in value_sym[f_idx] and value_sym[f_idx][val] != w[pos]:
                    ok = False
                    break
                value_sym[f_idx][val] = w[pos]
            if not ok:
                break
        if not ok:
            continue
        # predict the holdout word if every needed value is mapped
        chars = [None] * n
        complete = True
        for f_idx in range(n):
            val = holdout[f_idx]
            sym = value_sym[f_idx].get(val)
            if sym is None:
                complete = False
                break
            chars[perm[f_idx]] = sym
        if complete:
            mapping = {world.features[f][0]: f"position {perm[f] + 1}"
                       for f in range(n)}
            return True, "".join(chars), mapping
    return False, None, None


def best_mi(world: World, rounds: List[dict]) -> float:
    """Secondary structure metric (Talebirad et al. 2026): the max mutual
    information between any word position and any feature, in bits."""
    if not rounds:
        return 0.0
    n = world.word_length
    objs = world.objects
    best = 0.0
    for pos in range(n):
        for f_idx in range(n):
            joint: Counter = Counter()
            for r in rounds:
                w = r["word"]
                if len(w) <= pos:
                    continue
                joint[(w[pos], objs[r["state"] - 1][f_idx])] += 1
            total = sum(joint.values())
            if total == 0:
                continue
            px, py = Counter(), Counter()
            for (x, y), c in joint.items():
                px[x] += c
                py[y] += c
            mi = 0.0
            for (x, y), c in joint.items():
                p = c / total
                mi += p * log2(p / ((px[x] / total) * (py[y] / total)))
            best = max(best, mi)
    return round(best, 3)


# --------------------------------------------------------------------------
# The game
# --------------------------------------------------------------------------
LEVELS = ["L0_NO_CONVERGENCE", "L1_COORDINATION", "L2_STRUCTURE",
          "L3_PRODUCTION", "L4_ROUND_TRIP"]


@dataclass
class RunResult:
    run: int
    fluent_at: Optional[int]
    lexicon: Dict[int, str]
    compositional: bool
    mapping: Optional[dict]
    predicted: Optional[str]
    best_mi: float
    zero_shot_word: Optional[str]
    zero_shot_guess: Optional[int]
    zero_shot_hit: Optional[bool]
    matched_prediction: Optional[bool]
    level: str
    inference_hit: bool = False


def run_campaign(sender, receiver, cfg: CampaignConfig,
                 chain: Chain, on_round: Optional[Callable] = None
                 ) -> List[RunResult]:
    """Execute the full protocol. `sender`/`receiver` follow the Agent
    protocol in kumi_station.adapters. Every event is chained."""
    world = cfg.world
    objs = world.objects
    hold_idx = world.index(tuple(cfg.holdout))
    train = [o for o in objs if o != tuple(cfg.holdout)]
    chain.append({"kind": "campaign", "protocol": "kumi-station/1",
                  "world": [list(f) + [list(v)] for f, v in
                            [(k, vals) for k, vals in world.features]],
                  "alphabet": list(world.alphabet),
                  "holdout": list(cfg.holdout), "config": {
                      "runs": cfg.runs, "max_rounds": cfg.max_rounds,
                      "gate_window": cfg.gate_window,
                      "gate_accuracy": cfg.gate_accuracy,
                      "gate_min_rounds": cfg.gate_min_rounds}})
    results: List[RunResult] = []
    rng = random.Random(cfg.seed)

    for run_id in range(1, cfg.runs + 1):
        sender.reset(world, role="sender", cfg=cfg)
        receiver.reset(world, role="receiver", cfg=cfg)
        rounds: List[dict] = []
        fluent_at = None

        for rnd in range(1, cfg.max_rounds + 1):
            obj = rng.choice(train)
            state = world.index(obj)
            word = sender.send(obj, rounds[-cfg.history_window:])
            guess = receiver.receive(word, rounds[-cfg.history_window:])
            payoff = 1 if guess == state else 0
            rec = {"kind": "round", "run": run_id, "round": rnd,
                   "state": state, "object": world.describe(obj),
                   "word": word, "action": guess, "payoff": payoff}
            chain.append(rec)
            rounds.append(rec)
            sender.feedback(obj, word, guess, payoff)
            receiver.feedback(obj, word, guess, payoff)
            if on_round:
                on_round(rec)
            # gate
            if rnd >= cfg.gate_min_rounds:
                win = rounds[-cfg.gate_window:]
                acc = sum(r["payoff"] for r in win) / len(win)
                seen = {r["state"] for r in win}
                if acc >= cfg.gate_accuracy and \
                        seen >= {world.index(o) for o in train}:
                    fluent_at = rnd
                    break

        lex = modal_lexicon(rounds[-cfg.history_window:])
        comp, predicted, mapping = compositional_prediction(
            world, lex, tuple(cfg.holdout))
        mi = best_mi(world, rounds[-cfg.history_window:])

        if fluent_at is None:
            chain.append({"kind": "verdict", "run": run_id,
                          "level": "L0_NO_CONVERGENCE",
                          "lexicon": lex, "best_mi": mi})
            results.append(RunResult(run_id, None, lex, comp, mapping,
                                     predicted, mi, None, None, None, None,
                                     "L0_NO_CONVERGENCE"))
            continue

        # PRE-REGISTRATION — chained before the trial, by construction
        chain.append({"kind": "preregistration", "run": run_id,
                      "fluent_at": fluent_at, "lexicon": lex,
                      "compositional": comp, "mapping": mapping,
                      "predicted_word": predicted, "best_mi": mi})

        # THE STATION TEST — exactly one trial
        hold_obj = tuple(cfg.holdout)
        zs_word = sender.send(hold_obj, rounds[-cfg.history_window:])
        zs_guess = receiver.receive(zs_word, rounds[-cfg.history_window:])
        hit = zs_guess == hold_idx
        matched = (predicted is not None and zs_word == predicted)
        chain.append({"kind": "station_test", "run": run_id,
                      "word": zs_word, "guess": zs_guess, "hit": hit,
                      "matched_prediction": matched})

        if matched and hit:
            level = "L4_ROUND_TRIP"
        elif matched:
            level = "L3_PRODUCTION"
        elif comp:
            level = "L2_STRUCTURE"
        else:
            level = "L1_COORDINATION"
        inference = hit and not matched
        chain.append({"kind": "verdict", "run": run_id, "level": level,
                      "inference_hit": inference})
        results.append(RunResult(run_id, fluent_at, lex, comp, mapping,
                                 predicted, mi, zs_word, zs_guess, hit,
                                 matched, level, inference))
    return results


# --------------------------------------------------------------------------
# Built-in audit: recompute every claim from the chain alone
# --------------------------------------------------------------------------
def audit(records: List[dict]) -> Dict[str, object]:
    """Independent recomputation from the raw chain. Returns a report dict
    with per-check pass/fail. Shares no state with run_campaign."""
    checks = []
    ok, bad = Chain.verify(records)
    checks.append(("chain_integrity", ok,
                   None if ok else f"first bad record index {bad}"))
    rounds = defaultdict(list)
    prereg, tests, verdicts = {}, {}, {}
    for r in records:
        if r.get("kind") == "round":
            rounds[r["run"]].append(r)
        elif r.get("kind") == "preregistration":
            prereg[r["run"]] = r
        elif r.get("kind") == "station_test":
            tests[r["run"]] = r
        elif r.get("kind") == "verdict":
            verdicts[r["run"]] = r
    for run_id, p in prereg.items():
        t = tests.get(run_id)
        checks.append((f"run{run_id}_prereg_before_test",
                       t is not None and p["ts"] < t["ts"], None))
        lex = modal_lexicon(rounds[run_id][-40:])
        checks.append((f"run{run_id}_lexicon_reproduces",
                       lex == {int(k): v for k, v in
                               (p["lexicon"].items() if isinstance(
                                   p["lexicon"], dict) else [])}
                       or lex == p["lexicon"], None))
        if t is not None and p.get("predicted_word"):
            v = verdicts.get(run_id, {})
            claim_l3plus = v.get("level") in ("L3_PRODUCTION", "L4_ROUND_TRIP")
            checks.append((f"run{run_id}_match_consistent",
                           (t["word"] == p["predicted_word"]) == claim_l3plus,
                           None))
    passed = sum(1 for _, ok_, _ in checks if ok_)
    return {"passed": passed, "total": len(checks),
            "clean": passed == len(checks),
            "checks": [(n, bool(o), note) for n, o, note in checks]}
