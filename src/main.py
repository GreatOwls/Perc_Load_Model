from __future__ import annotations

from multiprocessing import freeze_support

from app.launcher import main

if __name__ == "__main__":
    freeze_support()  # the installed app starts itself again as the .pfd export's worker process
    raise SystemExit(main())
