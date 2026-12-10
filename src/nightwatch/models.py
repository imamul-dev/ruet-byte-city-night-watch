from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any

@dataclass
class CompiledRule:
    id: str
    priority: int
    when: dict[str, Any]
    decision: str
    reason: str
    freeze: bool = False
    stop: bool = False

@dataclass
class RuleSet:
    version: str
    default_decision: str
    default_reason: str
    rules: list[CompiledRule]

@dataclass
class Hold:
    seq: int
    account_id: str
    amount: int
    event: dict[str, Any]
    response: dict[str, Any]
    resolved: bool = False

@dataclass
class Session:
    session_id: str
    config: dict[str, Any]
    balances: dict[str, int]
    customer_accounts: dict[str, str]
    ruleset: RuleSet | None
    history: list[dict[str, Any]] = field(default_factory=list)
    responses: dict[int, tuple[str, int, dict[str, Any]]] = field(default_factory=dict)
    raw_payloads: dict[int, str] = field(default_factory=dict)
    pending: dict[int, Any] = field(default_factory=dict)
    next_seq: int = 2
    frozen: set[str] = field(default_factory=set)
    holds: dict[int, Hold] = field(default_factory=dict)
    confirmed_fraud: set[str] = field(default_factory=set)
    beneficiary_adds: list[dict[str, Any]] = field(default_factory=list)
    lock: Any = None
    gap_timeout_ms: int = 1500
    hold_capacity_per_hour: int = 0
    hold_usage: dict[str, int] = field(default_factory=dict)
    ended: bool = False
    compile_failed: bool = False
