import math
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor


class Budget:
    """The time a request has for slow work. Unlimited unless you say otherwise."""

    def __init__(self, seconds: float = math.inf) -> None:
        self.ends_at = time.monotonic() + seconds

    def spend[T](self, work: Callable[[], T], at_most: float = math.inf) -> T:
        """Do some work, or raise TimeoutError once its time is up.

        A connection's own timeout restarts whenever some data arrives, and doesn't
        cover looking up the server's address. So the work runs in a thread, which
        is left behind if it's late. Lambda may let that thread carry on during a
        later request, so only pass work that does no harm if it finishes then.
        """
        allowed = min(self.ends_at - time.monotonic(), at_most)
        if math.isinf(allowed):
            return work()
        if allowed <= 0:
            raise TimeoutError("There was no time left to start")
        worker = ThreadPoolExecutor(max_workers=1)
        try:
            return worker.submit(work).result(allowed)
        finally:
            worker.shutdown(wait=False)
