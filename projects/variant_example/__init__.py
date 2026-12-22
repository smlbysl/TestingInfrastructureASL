"""Example: one device with three variants, the same tests for all (asl_testing/bench/variants.py).

    A    status_a                                            stations/sim_a.toml
    B    other line, the status in two messages with other   stations/sim_b.toml
         names and scale, slower start, its own DUT class and rule
    C    like A, only one limit differs                      stations/sim_c.toml

    ASL_STATION=projects/variant_example/stations/sim_b.toml python -m pytest projects/variant_example/tests

variants.py: every difference.  icd/signals.py: the common names.  icd/variant_*/: the messages of one variant.
The rest is common. In a project of its own these are lib/project/ and lib/icd/. The messages have no checksum, to
stay short.
"""
