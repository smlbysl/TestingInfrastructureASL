"""Signals: one model of the DUT's interface over the messages of every variant (DESIGN.md Tasarım 13).

    project:  model (Group structures), Variant / From / To per variant, Interface; [tool.asl] signals
    station:  variant = "B"
    test:     bench.signals.status.wait(mode=2), .history.first(mode=1), bench.signals.command.set(...)
"""

__author__ = "İsmail Baysal"

from asl_testing.signals.mapping import From, Interface, Key, Last, Plan, To, Variant, Window, check_signals
from asl_testing.signals.model import Group, NotInVariant, SignalsError
from asl_testing.signals.view import Decoder, Encoder, InView, OutView, SignalHistory, SignalRecord, Signals

__all__ = ["Decoder", "Encoder", "From", "Group", "InView", "Interface", "Key", "Last", "NotInVariant", "OutView", "Plan",
           "SignalHistory", "SignalRecord", "Signals", "SignalsError", "To", "Variant", "Window", "check_signals"]
