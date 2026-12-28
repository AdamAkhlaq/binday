import math
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor


class Budget:
    """The time a request has for slow work. Unlimited unless you say otherwise."""

    def __init__(self, seconds: float = math.inf) -> None:
        self._ends_at = time.monotonic() + seconds

    @property
    def left(self) -> float:
        return self._ends_at - time.monotonic()

    def wait_for[T](self, work: Callable[[], T], leaving: float = 0) -> T:
        """Do work that changes nothing, or raise TimeoutError once its time is up.

        A connection's own timeout restarts whenever some data arrives, and doesn't
        cover looking up the server's address. So the work runs in a thread, which
        is left behind if it's late. Lambda pauses that thread after the reply, and
        it can carry on hours later during another request. So never save or send
        anything here.
        """
        allowed = self.left - leaving
        if math.isinf(allowed):
            return work()
        if allowed <= 0:
            raise TimeoutError("There was no time left to start")
        worker = ThreadPoolExecutor(max_workers=1)
        try:
            return worker.submit(work).result(allowed)
        finally:
            worker.shutdown(wait=False)

    def finish(self, work: Callable[[], None], needs: float) -> None:
        """Do work that changes something, which has to have its own time limit.

        It's never left behind, so it only starts if there's enough time.
        """
        if self.left < needs:
            raise TimeoutError("There was not enough time left to start")
        work()
