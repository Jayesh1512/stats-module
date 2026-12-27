"""Interfaces the domain needs from the outside world.

Spec: spec/CONVENTIONS.md section 7. Protocols only -- no implementations, no imports
of concrete libraries. The service depends on these names and nothing else, which is
what makes it testable without spawning a process and liftable into a server later.

orgmap.stats is pure and needs nothing from the outside: its facts arrive in the
request payload and its only output is the response envelope. There is no ClockPort
('today' is an input field), no LedgerPort (the caller passes the snapshot) and no
NetworkPort. The file is kept so the structure matches every other module and a
port can be added without reshaping the code.
"""
from __future__ import annotations
