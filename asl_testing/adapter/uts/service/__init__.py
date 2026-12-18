"""The UTS service shipped inside the package: its exe, its INI and the script object (ApiWrapper).

Put the files of the local UTS here (they are package data: pip install brings them):

    HttpCom.exe         the UTS program (EXE_NAME)
    HttpCom.ini         its INI (INI_NAME)
    <script object>     the module of the ApiWrapper; RealUtsAdapter.make_wrapper() imports it from
                        asl_testing.adapter.uts.service.<module>

The names below are the defaults of RealUtsAdapter (a station overrides them with [httpcom] exe / ini).
Change them to the real file names.
"""

from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parent
EXE_NAME = "HttpCom.exe"            # TODO (local AI): the real file name
INI_NAME = "HttpCom.ini"            # TODO (local AI): the real file name


def default_exe():
    """The exe in this folder, or None if it is not there."""
    path = SERVICE_DIR / EXE_NAME
    return path if path.exists() else None


def default_ini():
    """The INI in this folder, or None if it is not there."""
    path = SERVICE_DIR / INI_NAME
    return path if path.exists() else None
