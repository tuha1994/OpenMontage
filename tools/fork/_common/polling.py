"""Poll an existing task without ever issuing a second submission."""
import time


def poll_task(task_id, probe, *, timeout=120, interval=1, clock=time.monotonic, sleep=time.sleep):
    """probe returns (done, result) or raises for a terminal provider failure."""
    if timeout <= 0 or interval <= 0:
        raise ValueError("timeout and interval must be positive")
    deadline = clock() + timeout
    while clock() < deadline:
        done, result = probe(task_id)
        if done:
            return result
        sleep(max(0, min(interval, deadline - clock())))
    raise TimeoutError("Provider task is still pending")
