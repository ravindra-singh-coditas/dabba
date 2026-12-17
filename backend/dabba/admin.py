"""python -m dabba.admin NAME PHONE: add the first operations user. Everyone else is added in the ops app."""
import sys

from . import accounts
from .core import init_db, run

if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    init_db()
    run(accounts.create_user, "ops", sys.argv[1], sys.argv[2])
    print("Added.")
