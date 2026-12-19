"""Run one saved case and print the decision. python -m app.run_case C01"""

from __future__ import annotations

import sys

from app.config import ROOT, load_config
from app.crustdata import get_client
from app.graph import format_result, load_customers, run_customer


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python -m app.run_case C01")
    customer_id = sys.argv[1]
    cfg = load_config()
    if cfg["data_mode"] != "saved":
        raise SystemExit("Refusing to run live. Set DATA_MODE=saved. A live run spends credits.")
    client = get_client()
    try:
        result = run_customer(
            customer_id,
            client=client,
            db_path=ROOT / cfg["db_path"],
            customers=load_customers(),
        )
    finally:
        client.close()
    print(format_result(result))


if __name__ == "__main__":
    main()
