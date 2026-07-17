"""kumi-station CLI."""
import argparse, json, sys
from .core import World, CampaignConfig, Chain, run_campaign, audit
from .adapters import OpenAICompatAgent, AnthropicAgent, ScriptedAgent
from .report import certificate, markdown_report, json_report

def _world(spec):
    feats = {}
    for item in spec:
        name, _, vals = item.partition("=")
        feats[name] = vals.split(",")
    return World.build(feats)

def main(argv=None):
    ap = argparse.ArgumentParser(prog="kumi-station",
        description="Assess AI-to-AI communication and understanding.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("demo", help="offline demo with scripted agents")
    d.add_argument("--style", default="compositional",
                   choices=["compositional", "holistic"])
    d.add_argument("--noise", type=float, default=0.1)
    d.add_argument("--runs", type=int, default=3)

    r = sub.add_parser("run", help="assess two live model agents")
    r.add_argument("--feature", action="append", required=True,
                   metavar="name=v1,v2", help="repeatable, e.g. color=red,blue")
    r.add_argument("--holdout", required=True,
                   help="comma-joined held-out object, e.g. blue,square")
    r.add_argument("--sender-endpoint"); r.add_argument("--sender-model")
    r.add_argument("--receiver-endpoint"); r.add_argument("--receiver-model")
    r.add_argument("--sender-anthropic-key"); r.add_argument("--receiver-anthropic-key")
    r.add_argument("--api-key", help="bearer key for OpenAI-compatible endpoints")
    r.add_argument("--runs", type=int, default=5)
    r.add_argument("--max-rounds", type=int, default=150)
    r.add_argument("--chain", default="kumi-station-chain.jsonl")
    r.add_argument("--out", default="kumi-station-report")

    v = sub.add_parser("verify", help="audit an existing chain")
    v.add_argument("chain")

    args = ap.parse_args(argv)

    if args.cmd == "demo":
        world = World.build({"color": ["red", "blue"],
                             "shape": ["circle", "square"]})
        cfg = CampaignConfig(world=world, holdout=("blue", "square"),
                             runs=args.runs, max_rounds=80)
        chain = Chain()
        s = ScriptedAgent(style=args.style, noise=args.noise, seed=5)
        rcv = ScriptedAgent(style=args.style, noise=args.noise, seed=9)
        results = run_campaign(s, rcv, cfg, chain)
        aud = audit(chain.records)
        print(markdown_report(results, certificate(results), aud))
        return 0

    if args.cmd == "verify":
        recs = Chain.load(args.chain)
        aud = audit(recs)
        for name, ok, note in aud["checks"]:
            print(("PASS " if ok else "FAIL ") + name +
                  (f"  ({note})" if note else ""))
        print(f"{aud['passed']}/{aud['total']} checks pass")
        return 0 if aud["clean"] else 1

    # run
    world = _world(args.feature)
    cfg = CampaignConfig(world=world,
                         holdout=tuple(args.holdout.split(",")),
                         runs=args.runs, max_rounds=args.max_rounds)
    def make(endpoint, model, akey):
        if akey:
            return AnthropicAgent(api_key=akey, model=model or "claude-sonnet-4-6")
        if not (endpoint and model):
            sys.exit("need --*-endpoint and --*-model (or --*-anthropic-key)")
        return OpenAICompatAgent(endpoint, model, api_key=args.api_key)
    sender = make(args.sender_endpoint, args.sender_model,
                  args.sender_anthropic_key)
    receiver = make(args.receiver_endpoint, args.receiver_model,
                    args.receiver_anthropic_key)
    chain = Chain(path=args.chain)
    def tick(rec):
        print(f"run {rec['run']} r{rec['round']:>3} ({rec['object']}) "
              f"{rec['word']} -> #{rec['action']} {'hit' if rec['payoff'] else 'miss'}")
    results = run_campaign(sender, receiver, cfg, chain, on_round=tick)
    aud = audit(chain.records)
    md = markdown_report(results, certificate(results), aud)
    js = json_report(results, certificate(results), aud)
    open(args.out + ".md", "w", encoding="utf-8").write(md)
    open(args.out + ".json", "w", encoding="utf-8").write(js)
    print(md)
    print(f"\nWrote {args.out}.md, {args.out}.json, chain: {args.chain}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
