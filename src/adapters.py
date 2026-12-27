"""Concrete implementations of the ports.

Spec: spec/CONVENTIONS.md section 7. This is the only layer allowed to touch the
network, the disk, or the clock -- and therefore the only layer whose behaviour has
to match `effects` in lego.json. Keep it thin: parse and translate, do not decide.

orgmap.stats is pure, so this file is empty by design. The module declares no reads
and no writes: the Org snapshot arrives in the request and the counts leave on
stdout. There is no adapter to swap, exactly as in orgmap.org-project minus its one
palette adapter, which a stats counter has no use for.
"""
from __future__ import annotations
