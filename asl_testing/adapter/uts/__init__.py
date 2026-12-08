"""UTS adapter: the only package that knows how UTS is reached (paths, JSON, config, filters)."""

__author__ = "İsmail Baysal"

from asl_testing.adapter.uts.real import RealUtsAdapter

__all__ = ["RealUtsAdapter"]
