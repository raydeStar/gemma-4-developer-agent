"""Linux supervisor helpers for a child launched in its own process group."""

import os
import signal
import subprocess
import time


class ContractStopped(RuntimeError):
    pass


def wait_owned_child(child, stop_path, timeout, interval=0.1):
    deadline = time.monotonic() + timeout
    while True:
        if stop_path.exists():
            raise ContractStopped('Live adapter contract failed; owned task stopped')
        code = child.poll()
        if code is not None:
            return code
        if time.monotonic() >= deadline:
            raise subprocess.TimeoutExpired(child.args, timeout)
        time.sleep(interval)


def terminate_owned_group(child, timeout=15):
    # Call only for the Popen created here with start_new_session=True.
    if child.poll() is None and os.getpgid(child.pid) != child.pid:
        raise RuntimeError('Child does not own its process group')
    try:
        os.killpg(child.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        child.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(child.pid, signal.SIGKILL)
        child.wait(timeout=5)
