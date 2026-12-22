"""Example: one device with two variants, the same tests for both (asl_testing/bench/signals.py).

    variant A    RS-422, one big status message                    stations/sim_a.toml
    variant B    MIL-STD-1553, the same values in two messages     stations/sim_b.toml

    ASL_STATION=projects/variant_example/stations/sim_b.toml python -m pytest projects/variant_example/tests

channels.py, header.py, variants.py: common.  icd/signals.py: the common names.  icd/variant_*/: the messages of one
variant. In a project of its own these are lib/project/ and lib/icd/. The messages have no checksum, to stay short.
"""
