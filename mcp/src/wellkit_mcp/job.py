"""One file job, run by the server in a process of its own: a request on stdin, the reply on stdout."""

import json
import os
import sys
import threading
from pathlib import Path
from shutil import rmtree


def _leave_with_the_server(alive, folders):
    """End this job, and remove what it made, as soon as the server is gone."""
    os.read(alive, 1)  # nothing is ever written: it returns when the server's end closes
    for folder in (*folders, *folders):  # twice: a writer may still be adding a file
        rmtree(folder, ignore_errors=True)
    os._exit(1)


def main():
    reply = os.dup(1)
    os.dup2(2, 1)  # nothing but the reply may reach the pipe
    request = json.load(sys.stdin)
    private, staging = Path(request["private"]), Path(request["staging"])
    threading.Thread(target=_leave_with_the_server, args=(request["alive"], (private, staging)), daemon=True).start()

    from .files import Files
    from .server import file_answer

    files = Files(request["folder"], request["results"], root=request["root"])
    files.private, files.staging = private, staging
    answer = file_answer(files, request["name"], request["arguments"])
    with os.fdopen(reply, "w", encoding="utf-8") as out:
        json.dump({"answer": answer, "made": files.made}, out, ensure_ascii=False)
    os._exit(0)  # the watching thread must not turn a finished job into a failed one


if __name__ == "__main__":
    main()
