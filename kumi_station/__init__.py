"""組 Kumi Station — assess whether two AI agents genuinely understand
each other, not just exchange fluent messages.

The Kumi Station Protocol: emerge → withhold → pre-register → one trial →
verdict by arrival → hash-chained audit.
"""
__version__ = "1.0.0"
from .core import (World, CampaignConfig, Chain, run_campaign, audit,
                   modal_lexicon, compositional_prediction, best_mi, LEVELS)
from .adapters import OpenAICompatAgent, AnthropicAgent, ScriptedAgent
from .report import certificate, markdown_report, json_report
