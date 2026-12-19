"""Run one saved case and print the decision. python -m app.run_case C01"""

from __future__ import annotations

import os
import sys

from app.config import ROOT, load_config
from app.crustdata import get_client
from app.graph import format_result, load_customers, run_customer
from app.llm import EmailDraft, from_config
from app.mail import open_mailer


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python -m app.run_case C01")
    customer_id = sys.argv[1]
    cfg = load_config()
    if cfg["data_mode"] != "saved":
        raise SystemExit("Refusing to run live. Set DATA_MODE=saved. A live run spends credits.")
    use_model = "--template" not in sys.argv
    llm = from_config(cfg) if use_model else None

    def complete(task, variables):
        return llm.complete_json(task, variables, EmailDraft)

    client = get_client()
    mailer = open_mailer(cfg)
    customers = load_customers()
    try:
        result = run_customer(
            customer_id,
            client=client,
            db_path=ROOT / cfg["db_path"],
            customers=customers,
            mailer=mailer,
            complete=complete if use_model else None,
            vendor=os.environ.get("VENDOR_NAME", "Ledgerline (demo vendor)"),
        )
    finally:
        client.close()
    rendered = (result.get("draft") or {}).get("rendered") or ""
    name = (customers.get(customer_id) or {}).get("contact_name") or ""
    text = format_result(result)
    if name and name in text:
        text = text.replace(name, "[name held]")
    print(text)
    if rendered and "act:sent" in (result.get("trace") or []):
        print(f"Sent. Mailbox has {len(mailer.poll())} message(s).")


if __name__ == "__main__":
    main()
