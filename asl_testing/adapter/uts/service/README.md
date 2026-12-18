# UTS service folder

Put here (your local repository, not this one):

| File | What |
|---|---|
| `HttpCom.exe` (or the real name, `EXE_NAME` in `__init__.py`) | the UTS program; the adapter starts it if UTS does not answer |
| `HttpCom.ini` (`INI_NAME`) | its INI; the adapter rewrites it from the station lines when they differ |
| the script object module (ApiWrapper) | imported by `RealUtsAdapter.make_wrapper()` |

Everything in this folder is package data (`pyproject.toml`), so `pip install` brings it.
A station overrides the paths with `[httpcom] exe = "..."`, `ini = "..."`.
