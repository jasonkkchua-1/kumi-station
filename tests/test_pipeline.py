import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kumi_station import (World, CampaignConfig, Chain, run_campaign, audit,
                          ScriptedAgent, certificate)

def _cfg(runs=2, seed=7):
    world = World.build({"color": ["red", "blue"],
                         "shape": ["circle", "square"]})
    return CampaignConfig(world=world, holdout=("blue", "square"),
                          runs=runs, max_rounds=80, seed=seed)

def test_compositional_agents_reach_L4():
    cfg = _cfg()
    chain = Chain()
    res = run_campaign(ScriptedAgent("compositional", 0.05, 1),
                       ScriptedAgent("compositional", 0.05, 2), cfg, chain)
    assert any(r.level == "L4_ROUND_TRIP" for r in res), \
        [r.level for r in res]
    assert audit(chain.records)["clean"]

def test_holistic_agents_do_not_reach_L3():
    cfg = _cfg(runs=3, seed=11)
    chain = Chain()
    res = run_campaign(ScriptedAgent("holistic", 0.0, 3),
                       ScriptedAgent("holistic", 0.0, 4), cfg, chain)
    assert all(r.level not in ("L3_PRODUCTION", "L4_ROUND_TRIP")
               for r in res), [r.level for r in res]

def test_tamper_detection():
    cfg = _cfg(runs=1)
    chain = Chain()
    run_campaign(ScriptedAgent("compositional", 0.0, 5),
                 ScriptedAgent("compositional", 0.0, 6), cfg, chain)
    recs = [dict(r) for r in chain.records]
    for r in recs:
        if r["kind"] == "round":
            r["payoff"] = 1 - r["payoff"]   # tamper
            break
    ok, idx = Chain.verify(recs)
    assert not ok and idx is not None

def test_certificate_shape():
    cfg = _cfg(runs=1)
    chain = Chain()
    res = run_campaign(ScriptedAgent("compositional", 0.0, 7),
                       ScriptedAgent("compositional", 0.0, 8), cfg, chain)
    cert = certificate(res)
    assert cert["best_level"] in ("L4_ROUND_TRIP", "L3_PRODUCTION",
                                  "L2_STRUCTURE")
    assert abs(sum(cert["distribution"].values()) - len(res)) == 0

if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn(); print("PASS", name)
    print("all tests pass")
