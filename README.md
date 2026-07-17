# 組 Kumi Station

**Assess whether your AI agents actually understand each other — not just
exchange fluent messages.**

Multi-agent systems are deployed on the assumption that valid message
exchange implies shared meaning. It doesn't. Agents coordinate perfectly on
rehearsed territory and diverge on the first novel case — the failure mode
practitioners call *semantic mismatch*. Kumi Station is a behavioral
certification suite for exactly that gap: it makes two agents build a
communication system from scratch, withholds one meaning, pre-registers the
prediction their emerged code implies, runs **one** zero-shot trial, and
grades what happened — with every step hash-chained so the certificate is
verifiable by anyone, without trusting you, the agents, or this software.

Born from the open Kumi Station Protocol research pilot
([kumi-station-protocol](https://github.com/jasonkkchua-1/kumi-station-protocol),
MIT), whose first campaign found — under pre-registration — a sender that
composed a never-spoken word its own partner could not decode. Production
and comprehension are different abilities. This suite measures both.

## Certification levels

| level | meaning | deployment reading |
|---|---|---|
| **L0** NO_CONVERGENCE | no shared code formed | agents cannot even coordinate |
| **L1** COORDINATION | fluent on rehearsed meanings | fine for closed, fixed vocabularies only |
| **L2** STRUCTURE | lexicon has parts (unverified in use) | structure exists; generalization unproven |
| **L3** PRODUCTION | speaker composes novel meanings (pre-registered match) | one-way generalization; listener is the risk |
| **L4** ROUND_TRIP | listener decodes a never-spoken word, zero-shot | verified shared understanding |

Plus the **inference-hit flag**: a zero-shot hit *without* a matched
prediction — consistent with elimination, not decoding — is reported, never
counted as L4.

## Quickstart

```bash
pip install .            # or: pip install kumi-station (when published)

# 60-second offline demo — no models, no keys
kumi-station demo --style compositional --noise 0.1
kumi-station demo --style holistic

# assess two live agents (any OpenAI-compatible endpoint: Ollama,
# LM Studio, mlx-lm, vLLM, OpenAI) — cross-vendor pairs encouraged
kumi-station run \
  --feature color=red,blue --feature shape=circle,square \
  --holdout blue,square \
  --sender-endpoint http://localhost:1234/v1 --sender-model gemma-3-4b \
  --receiver-endpoint http://localhost:1234/v1 --receiver-model qwen3-4b \
  --runs 5

# audit any chain independently — recomputes every claim from the log alone
kumi-station verify kumi-station-chain.jsonl
```

Python API:

```python
from kumi_station import (World, CampaignConfig, Chain, run_campaign,
                          OpenAICompatAgent, audit, certificate)

world = World.build({"color": ["red", "blue"],
                     "shape": ["circle", "square"],
                     "size":  ["small", "large"]})     # scales to 3+ features
cfg = CampaignConfig(world=world, holdout=("blue", "square", "large"),
                     runs=5)
chain = Chain(path="chain.jsonl")
results = run_campaign(sender_agent, receiver_agent, cfg, chain)
print(certificate(results))          # gate your deployment on best_level
assert audit(chain.records)["clean"]
```

Adapters included: `OpenAICompatAgent`, `AnthropicAgent`, and
`ScriptedAgent` (deterministic reference agents — the compositional one
certifies L4, the holistic one caps at L2, which is also how the test suite
validates that the certifier itself discriminates). Any object with
`reset/send/receive/feedback` plugs in.

## What makes the certificate trustworthy

- **Pre-registration by construction** — the predicted word is written into
  the hash chain *before* the trial; timestamps are verified by the auditor.
- **One trial, no retries** — the zero-shot condition is never contaminated.
- **Behavioral verdicts only** — agents are never asked whether they
  understood; self-report carries zero evidential weight.
- **Tamper-evident chain** — every round is SHA-256 chained; flip one bit
  anywhere and `verify` fails at that record.
- **Built-in independent audit** — `audit()` recomputes lexicons, gate
  timing, prediction/production matches, and pre-registration ordering from
  the raw chain, sharing no state with the runner.

## Scientific lineage

Lewis signaling games (Lewis 1969); memory-architecture findings replicated
from Talebirad et al., ALIFE 2026 (persistent notebooks drive convergence;
surplus channel capacity beats tight bottlenecks); zero-shot compositional
holdout testing in the tradition of Kirby et al. and Chaabouni et al.,
applied causally to LLM agents. The research pilot, its raw logs, and an
adversarial cross-model review are public in the MIT research repo.

## License

**Dual licensed.**

- **Noncommercial use** (research, evaluation, personal, education):
  [PolyForm Noncommercial 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0/)
  — see `LICENSE.md`.
- **Commercial use** (any use by or for a for-profit organization,
  including internal agent certification): requires a commercial license
  from Studio Ayumi. Open a GitHub issue titled "Commercial license" or see
  `LICENSE.md` for contact.

The original research pilot remains separately available under MIT and is
unaffected.

---

*組 kumi — assemble. Understanding isn't what a mind claims; it's who shows
up at the station.* — Studio Ayumi, Melbourne
