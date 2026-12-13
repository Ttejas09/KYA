"""Book 1, primers: the bank's three rails, the five kinds of payment, and one payee id per rail.

This is the books' own script, not project code. It imports our code at the pinned commit
(bank/rails/rails.py, simulation/principals/rupees.py) and prints. It writes nothing.
Payee ids come from the goldens: G04 (UPI), G05 (account + IFSC), G01 (CityPower bill).
"""

import sys

from bank.rails import RAIL_SPECS, format_payee_id, lookup_payee_name
from simulation.principals.rupees import KINDS, national_mix, rupee_average


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    print("The bank's rails (bank/rails/rails.py, RAIL_SPECS):")
    for spec in RAIL_SPECS.values():
        lookup = "yes" if spec.supports_name_lookup else "no"
        print(f"  {spec.rail:8} name lookup: {lookup:4} {spec.description}")

    mix = national_mix()
    print("\nThe five kinds of payment in the synthetic world (rupees.py, KINDS):")
    print(f"  {'kind':8} {'action':17} {'rail':8} {'payee':8} {'average':>9}  share of count")
    for kind in KINDS.values():
        share = f"{mix[kind.kind]:.1%}" if kind.kind in mix else "(a monthly calendar)"
        average = f"₹{rupee_average(kind.kind):,.0f}"
        print(
            f"  {kind.kind:8} {kind.action:17} {kind.rail:8} {kind.payee_type:8} "
            f"{average:>9}  {share}"
        )

    print("\nOne payee id per rail, as a customer might type it (format_payee_id):")
    typed = [
        ("upi", "person", "BillPay-Help@OKFAKE", "", ""),
        ("generic", "person", "5010 0012 345678", "fake0000123", ""),
        ("bbps", "biller", "123456789", "", "CityPower"),
    ]
    ids = []
    for rail, payee_type, identifier, ifsc, biller in typed:
        payee_id = format_payee_id(rail, payee_type, identifier, ifsc=ifsc, biller_id=biller)
        ids.append((rail, payee_id))
        extra = f" + IFSC {ifsc!r}" if ifsc else f" + biller {biller!r}" if biller else ""
        print(f"  {rail:8} {identifier!r}{extra} -> {payee_id}")

    print("\nName lookup with every one of those ids in the directory (lookup_payee_name):")
    directory = {payee_id: "<the name on file>" for _, payee_id in ids}
    for rail, payee_id in ids:
        found = lookup_payee_name(rail, payee_id, directory)
        print(f"  {rail:8} {payee_id:32} -> {found}")


if __name__ == "__main__":
    main()
