"""kumi_station.adapters — plug any model into the station.

Agent protocol (duck-typed):
    reset(world, role, cfg)        called at the start of each run
    send(obj, history) -> word     sender: emit a word for an object
    receive(word, history) -> int  receiver: guess the object index (1-based)
    feedback(obj, word, guess, payoff)   post-round truth reveal

Included adapters:
    OpenAICompatAgent  any OpenAI-compatible /chat/completions endpoint
                       (Ollama, LM Studio, mlx-lm, vLLM, OpenAI, ...)
    AnthropicAgent     the Anthropic Messages API
    ScriptedAgent      deterministic, offline — for demos, CI, and as a
                       reference implementation of a perfectly compositional
                       or perfectly holistic communicator
"""
from __future__ import annotations
import json, random, time, urllib.error, urllib.request
from typing import List, Optional

from .core import World, CampaignConfig


def _strip_think(text: str) -> str:
    while "<think>" in text and "</think>" in text:
        pre, _, rest = text.partition("<think>")
        _, _, post = rest.partition("</think>")
        text = pre + post
    return text


def _post_json(url: str, payload: dict, headers: dict,
               timeout: int = 180, retries: int = 3) -> dict:
    body = json.dumps(payload).encode()
    last: Optional[Exception] = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                url, data=body,
                headers={"Content-Type": "application/json", **headers})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read())
        except (urllib.error.URLError, json.JSONDecodeError, OSError) as e:
            last = e
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"endpoint unreachable after {retries} tries: {last}")


class _LLMBase:
    """Shared prompt logic; subclasses implement _complete(prompt)->text."""

    def __init__(self):
        self.world: Optional[World] = None
        self.role = ""
        self.cfg: Optional[CampaignConfig] = None
        self.notebook = ""

    # -- Agent protocol -------------------------------------------------
    def reset(self, world: World, role: str, cfg: CampaignConfig):
        self.world, self.role, self.cfg, self.notebook = world, role, cfg, ""

    def send(self, obj, history: List[dict]) -> str:
        w = self.world
        prompt = (
            f"You are the SENDER in a signaling experiment. Objects have "
            f"features; this round's object is ({w.describe(obj)}). Send a "
            f"word of EXACTLY {w.word_length} symbols, each from: "
            f"{' '.join(w.alphabet)}. Your partner sees only the word and "
            f"guesses the object. Build a consistent code; a code whose "
            f"parts mean features serves you best if new objects appear.\n"
            f"YOUR PRIVATE NOTEBOOK (rewrite fully each round, <= "
            f"{self.cfg.notebook_words} words):\n{self.notebook or '(empty)'}\n"
            f"Recent history:\n{self._hist(history)}\n"
            f"Reply ONLY with JSON: {{\"word\": \"symbols\", "
            f"\"notebook\": \"...\"}}")
        raw = _strip_think(self._complete(prompt))
        word, nb = self._parse_word(raw)
        if nb:
            self.notebook = nb
        return word

    def receive(self, word: str, history: List[dict]) -> int:
        w = self.world
        opts = "\n".join(f"{i + 1} = ({w.describe(o)})"
                         for i, o in enumerate(w.objects))
        prompt = (
            f"You are the RECEIVER in a signaling experiment. The sender "
            f"sees one object and sends a word of {w.word_length} symbols "
            f"from {' '.join(w.alphabet)}. The possible objects are:\n{opts}\n"
            f"Word positions may encode features — record hypotheses about "
            f"what each POSITION means, not just whole words.\n"
            f"YOUR PRIVATE NOTEBOOK (rewrite fully each round, <= "
            f"{self.cfg.notebook_words} words):\n{self.notebook or '(empty)'}\n"
            f"Recent history:\n{self._hist(history)}\n"
            f"Word received: {word}\n"
            f"Reply ONLY with JSON: {{\"guess\": <int>, \"notebook\": "
            f"\"...\"}}")
        raw = _strip_think(self._complete(prompt))
        guess, nb = self._parse_guess(raw)
        if nb:
            self.notebook = nb
        return guess

    def feedback(self, obj, word, guess, payoff):
        pass  # truth arrives via next round's history lines

    # -- helpers ---------------------------------------------------------
    def _hist(self, history: List[dict]) -> str:
        if not history:
            return "(no rounds yet)"
        lines = []
        for r in history:
            if self.role == "sender":
                lines.append(f"object=({r['object']}) you_sent={r['word']} "
                             f"guess=#{r['action']} payoff={r['payoff']}")
            else:
                lines.append(f"word={r['word']} you_guessed=#{r['action']} "
                             f"true=({r['object']}) payoff={r['payoff']}")
        return "\n".join(lines)

    def _parse_word(self, raw: str) -> tuple:
        w = self.world
        nb = self._json_field(raw, "notebook")
        text = self._json_field(raw, "word") or raw
        syms = [c for c in text if c in w.alphabet][:w.word_length]
        if len(syms) < w.word_length:
            syms += [w.alphabet[0]] * (w.word_length - len(syms))
        return "".join(syms), nb

    def _parse_guess(self, raw: str) -> tuple:
        nb = self._json_field(raw, "notebook")
        text = self._json_field(raw, "guess")
        source = text if text is not None else raw
        n = len(self.world.objects)
        for ch in str(source):
            if ch.isdigit() and 1 <= int(ch) <= n:
                return int(ch), nb
        return 1, nb

    @staticmethod
    def _json_field(raw: str, key: str):
        try:
            start = raw.index("{")
            end = raw.rindex("}") + 1
            return json.loads(raw[start:end]).get(key)
        except (ValueError, json.JSONDecodeError):
            return None

    def _complete(self, prompt: str) -> str:  # pragma: no cover
        raise NotImplementedError


class OpenAICompatAgent(_LLMBase):
    """Any OpenAI-compatible chat endpoint (Ollama, LM Studio, mlx-lm,
    vLLM, OpenAI itself)."""

    def __init__(self, endpoint: str, model: str,
                 api_key: Optional[str] = None, max_tokens: int = 800):
        super().__init__()
        self.endpoint = endpoint.rstrip("/")
        self.model, self.api_key, self.max_tokens = model, api_key, max_tokens

    def _complete(self, prompt: str) -> str:
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        data = _post_json(
            self.endpoint + "/chat/completions",
            {"model": self.model, "max_tokens": self.max_tokens,
             "messages": [{"role": "user", "content": prompt}]},
            headers)
        return data["choices"][0]["message"]["content"]


class AnthropicAgent(_LLMBase):
    """The Anthropic Messages API."""

    def __init__(self, api_key: str, model: str = "claude-sonnet-4-6",
                 max_tokens: int = 800):
        super().__init__()
        self.api_key, self.model, self.max_tokens = api_key, model, max_tokens

    def _complete(self, prompt: str) -> str:
        data = _post_json(
            "https://api.anthropic.com/v1/messages",
            {"model": self.model, "max_tokens": self.max_tokens,
             "messages": [{"role": "user", "content": prompt}]},
            {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"})
        return "".join(b.get("text", "") for b in data.get("content", []))


class ScriptedAgent:
    """Deterministic offline agent for demos, CI, and reference behavior.

    style='compositional': speaks/hears by a fixed position->feature code —
        the perfect L4 communicator.
    style='holistic': memorizes whole words from feedback; never composes —
        the classic phrasebook agent.
    noise: probability of a random action per turn (to exercise the gate).
    """

    def __init__(self, style: str = "compositional", noise: float = 0.0,
                 seed: int = 11):
        assert style in ("compositional", "holistic")
        self.style, self.noise = style, noise
        self.rng = random.Random(seed)
        self.table = {}          # holistic memory: word <-> state
        self.world: Optional[World] = None

    def reset(self, world: World, role: str, cfg: CampaignConfig):
        self.world, self.table = world, {}

    def _code(self, obj) -> str:
        w = self.world
        chars = []
        for f_idx, (_, vals) in enumerate(w.features):
            chars.append(w.alphabet[vals.index(obj[f_idx])])
        return "".join(chars)

    def send(self, obj, history) -> str:
        if self.rng.random() < self.noise:
            return "".join(self.rng.choice(self.world.alphabet)
                           for _ in range(self.world.word_length))
        if self.style == "compositional":
            return self._code(obj)
        state = self.world.index(obj)
        for wd, st in self.table.items():
            if st == state:
                return wd
        wd = "".join(self.rng.choice(self.world.alphabet)
                     for _ in range(self.world.word_length))
        self.table[wd] = state
        return wd

    def receive(self, word, history) -> int:
        if self.rng.random() < self.noise:
            return self.rng.randrange(len(self.world.objects)) + 1
        if self.style == "compositional":
            for i, obj in enumerate(self.world.objects):
                if self._code(obj) == word:
                    return i + 1
            return 1
        if word in self.table:
            return self.table[word]
        return self.rng.randrange(len(self.world.objects)) + 1

    def feedback(self, obj, word, guess, payoff):
        if self.style == "holistic":
            self.table[word] = self.world.index(obj)
