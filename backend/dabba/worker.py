"""python -m dabba.worker: runs due jobs every 30 seconds."""
import logging, time

from .core import init_db
from .jobs import tick

log = logging.getLogger("dabba.worker")

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    init_db()
    while True:
        try:
            done = {k: v for k, v in tick().items() if v}
            if done:
                log.info("jobs %s", sorted(done))
        except Exception as e:  # keep going; the job is retried on the next tick
            log.error("job failed: %s", type(e).__name__)
        time.sleep(30)
