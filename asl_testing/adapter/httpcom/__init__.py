"""HttpCom adapter: the only package that knows how HttpCom is reached (paths, JSON, config, filters)."""

__author__ = "İsmail Baysal"

from asl_testing.adapter.httpcom.real import RealHttpComAdapter

__all__ = ["RealHttpComAdapter"]
