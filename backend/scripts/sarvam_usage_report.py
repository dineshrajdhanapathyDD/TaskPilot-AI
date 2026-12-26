"""Print Sarvam usage for one UTC month from the DynamoDB table. Read-only (query only).

Run from the backend folder, with AWS credentials for the account that holds the table:

    python scripts/sarvam_usage_report.py --table taskpilot-demo-data --region ap-south-1
    python scripts/sarvam_usage_report.py --period 2026-12 --inr-per-credit 1.0

Estimated credits = estimated INR / INR per credit. The credit exchange rate is an assumption
until it is confirmed in the Sarvam dashboard.
"""

import argparse
import sys
from pathlib import Path

import boto3

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.sarvam.rates import DEFAULT_INR_PER_CREDIT, is_priced  # noqa: E402
from app.sarvam.usage import COUNTERS, DynamoUsageStore, current_period  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--table", required=True, help="DynamoDB table name, for example taskpilot-demo-data")
    parser.add_argument("--region", default="ap-south-1")
    parser.add_argument("--period", default=current_period(), help="UTC month as YYYY-MM")
    parser.add_argument("--inr-per-credit", type=float, default=DEFAULT_INR_PER_CREDIT)
    args = parser.parse_args()

    table = boto3.resource("dynamodb", region_name=args.region).Table(args.table)
    usage = DynamoUsageStore(table).read(args.period)

    print(f"Sarvam usage for {args.period} (UTC). INR per credit: {args.inr_per_credit} (assumed)")
    if not usage:
        print("No usage recorded for this month.")
        return

    total_inr = 0.0
    for model in sorted(usage):
        counters = usage[model]
        total_inr += counters.get("est_inr", 0.0)
        flag = "" if is_priced(model) else "  [NO RATE: cost not estimated]"
        print(f"\n{model}{flag}")
        for name in COUNTERS:
            if name in counters:
                print(f"  {name:14} {counters[name]:,.4f}" if name == "est_inr" else f"  {name:14} {counters[name]:,.0f}")
        print(f"  {'est_credits':14} {counters.get('est_inr', 0.0) / args.inr_per_credit:,.2f}")

    print(f"\nTOTAL est_inr {total_inr:,.4f}  est_credits {total_inr / args.inr_per_credit:,.2f}")


if __name__ == "__main__":
    main()
