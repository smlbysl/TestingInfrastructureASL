"""Errors of the station file and the station tool."""

__author__ = "İsmail Baysal"


class StationError(Exception):
    """The station file is missing, unreadable or does not fit the project, or the station is not ready."""
