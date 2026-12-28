"""What the file tools need from the operating system, the same names on each.

``open_root`` holds the served folder, ``open_file`` opens one file under it without following a link,
``walk`` lists it, ``lock`` says whether another server uses a folder, and ``tie`` and ``wait_for_end``
let a job notice that its server is gone.
"""

import os

if os.name == "nt":
    from ._windows import *  # noqa: F403
else:
    from ._posix import *  # noqa: F403
