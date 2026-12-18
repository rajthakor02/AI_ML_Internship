"""Practical 9: Expense Splitter using integer paise, two-heap greedy settlement, and JSON."""

from __future__ import annotations

import argparse
import heapq
import json
import tempfile
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Mapping, Sequence


def rupees_to_paise(amount: int | float | str | Decimal) -> int:
    """Convert a rupee amount into exact integer paise (at most 2 decimal places)."""
    if isinstance(amount, bool):
        raise ValueError("Amount cannot be a boolean.")
    try:
        dec = Decimal(str(amount).strip()) if isinstance(amount, str) else Decimal(str(amount))
    except InvalidOperation as exc:
        raise ValueError(f"Invalid amount '{amount}'.") from exc

    if not dec.is_finite():
        raise ValueError(f"Invalid amount '{amount}'.")

    scaled = dec * 100
    if scaled != scaled.to_integral_value():
        raise ValueError(f"Amount '{amount}' has more than 2 decimal places (sub-paisa precision).")

    return int(scaled)


def paise_to_rupees_str(paise: int) -> str:
    """Format integer paise as a signed rupee string (e.g., 'Rs 300.00' or '-Rs 300.00')."""
    sign = "-" if paise < 0 else ""
    abs_p = abs(paise)
    return f"{sign}Rs {abs_p // 100}.{abs_p % 100:02d}"


def split_equally_paise(total_paise: int, participants: Sequence[str]) -> dict[str, int]:
    """Split integer paise across participants, distributing remainder paise without loss."""
    if total_paise <= 0:
        raise ValueError("Expense amount must be greater than 0.")
    if not participants:
        raise ValueError("At least one participant is required.")

    cleaned = [p.strip() for p in participants]
    if any(not p for p in cleaned):
        raise ValueError("Participant names cannot be empty.")
    if len(set(cleaned)) != len(cleaned):
        raise ValueError("Duplicate participants are not allowed in an equal split.")

    base, remainder = divmod(total_paise, len(cleaned))
    shares: dict[str, int] = {}
    for idx, member in enumerate(cleaned):
        shares[member] = base + (1 if idx < remainder else 0)
    return shares


class ExpenseSplitter:
    """Group expense tracker storing amounts in integer paise and settling via two heaps."""

    def __init__(self) -> None:
        self.groups: dict[str, dict] = {}

    def create_group(self, group_name: str, members: Sequence[str]) -> dict:
        """Create a new expense group with unique non-empty member names."""
        clean_group = group_name.strip()
        if not clean_group:
            raise ValueError("Group name cannot be empty.")
        if clean_group in self.groups:
            raise ValueError(f"Group '{clean_group}' already exists.")

        clean_members: list[str] = []
        seen: set[str] = set()
        for raw_member in members:
            member = raw_member.strip()
            if not member:
                raise ValueError("Member name cannot be empty.")
            if member in seen:
                raise ValueError(f"Duplicate member '{member}' in group.")
            seen.add(member)
            clean_members.append(member)

        if len(clean_members) < 2:
            raise ValueError("A group must have at least 2 members.")

        self.groups[clean_group] = {
            "name": clean_group,
            "members": clean_members,
            "expenses": [],
        }
        return self.get_group(clean_group)

    def get_group(self, group_name: str) -> dict:
        """Fetch group data by name."""
        clean_group = group_name.strip()
        if clean_group not in self.groups:
            raise ValueError(f"Group '{clean_group}' not found.")
        return self.groups[clean_group]

    def list_groups(self) -> list[str]:
        """Return sorted list of group names."""
        return sorted(self.groups.keys())

    def add_equal_expense(
        self,
        group_name: str,
        description: str,
        paid_by: str,
        amount_rupees: int | float | str | Decimal,
        participants: Sequence[str] | None = None,
    ) -> dict:
        """Record an expense split equally among participants (defaults to all group members)."""
        group = self.get_group(group_name)
        clean_desc = description.strip()
        if not clean_desc:
            raise ValueError("Expense description cannot be empty.")

        payer = paid_by.strip()
        if payer not in group["members"]:
            raise ValueError(f"Payer '{payer}' is not a member of group '{group['name']}'.")

        target_members = list(group["members"]) if participants is None else [p.strip() for p in participants]
        for member in target_members:
            if member not in group["members"]:
                raise ValueError(f"Participant '{member}' is not a member of group '{group['name']}'.")

        amount_paise = rupees_to_paise(amount_rupees)
        shares_paise = split_equally_paise(amount_paise, target_members)

        expense = {
            "id": len(group["expenses"]) + 1,
            "description": clean_desc,
            "paid_by": payer,
            "amount_paise": amount_paise,
            "split_type": "EQUAL",
            "shares_paise": shares_paise,
        }
        group["expenses"].append(expense)
        return expense

    def add_custom_expense(
        self,
        group_name: str,
        description: str,
        paid_by: str,
        amount_rupees: int | float | str | Decimal,
        custom_shares_rupees: Mapping[str, int | float | str | Decimal],
    ) -> dict:
        """Record an expense with explicit custom shares that must sum exactly to total amount."""
        group = self.get_group(group_name)
        clean_desc = description.strip()
        if not clean_desc:
            raise ValueError("Expense description cannot be empty.")

        payer = paid_by.strip()
        if payer not in group["members"]:
            raise ValueError(f"Payer '{payer}' is not a member of group '{group['name']}'.")

        amount_paise = rupees_to_paise(amount_rupees)
        if amount_paise <= 0:
            raise ValueError("Expense amount must be greater than 0.")
        if not custom_shares_rupees:
            raise ValueError("Custom shares cannot be empty.")

        shares_paise: dict[str, int] = {}
        for raw_member, raw_share in custom_shares_rupees.items():
            member = raw_member.strip()
            if member not in group["members"]:
                raise ValueError(f"Participant '{member}' is not a member of group '{group['name']}'.")
            if member in shares_paise:
                raise ValueError(f"Duplicate participant '{member}' in custom shares.")
            share_p = rupees_to_paise(raw_share)
            if share_p < 0:
                raise ValueError(f"Custom share for '{member}' cannot be negative.")
            shares_paise[member] = share_p

        shares_sum = sum(shares_paise.values())
        if shares_sum != amount_paise:
            raise ValueError(
                f"Custom shares total ({paise_to_rupees_str(shares_sum)}) must equal "
                f"expense total ({paise_to_rupees_str(amount_paise)})."
            )

        expense = {
            "id": len(group["expenses"]) + 1,
            "description": clean_desc,
            "paid_by": payer,
            "amount_paise": amount_paise,
            "split_type": "CUSTOM",
            "shares_paise": shares_paise,
        }
        group["expenses"].append(expense)
        return expense

    def compute_balances(self, group_name: str) -> dict[str, int]:
        """Compute net balance (in integer paise) for each member; sum is guaranteed to be 0."""
        group = self.get_group(group_name)
        balances: dict[str, int] = {member: 0 for member in group["members"]}

        for expense in group["expenses"]:
            balances[expense["paid_by"]] += expense["amount_paise"]
            for member, share_paise in expense["shares_paise"].items():
                balances[member] -= share_paise

        total = sum(balances.values())
        if total != 0:
            raise RuntimeError(f"Balance invariant violated: net sum is {total} paise instead of 0.")

        return balances

    def suggest_settlements(self, group_name: str) -> list[dict]:
        """Match biggest debtor with biggest creditor greedily using two max-heaps."""
        balances = self.compute_balances(group_name)

        # Python's heapq is a min-heap, so store negated magnitudes for max-heap behavior.
        creditors_heap: list[tuple[int, str]] = []
        debtors_heap: list[tuple[int, str]] = []

        for member, balance in balances.items():
            if balance > 0:
                heapq.heappush(creditors_heap, (-balance, member))
            elif balance < 0:
                heapq.heappush(debtors_heap, (balance, member))  # balance is already negative

        settlements: list[dict] = []
        while creditors_heap and debtors_heap:
            neg_cred, creditor = heapq.heappop(creditors_heap)
            neg_debt, debtor = heapq.heappop(debtors_heap)

            cred_amount = -neg_cred
            debt_amount = -neg_debt
            transfer = min(cred_amount, debt_amount)

            settlements.append(
                {
                    "from": debtor,
                    "to": creditor,
                    "amount_paise": transfer,
                    "amount_display": paise_to_rupees_str(transfer),
                }
            )

            rem_cred = cred_amount - transfer
            rem_debt = debt_amount - transfer
            if rem_cred > 0:
                heapq.heappush(creditors_heap, (-rem_cred, creditor))
            if rem_debt > 0:
                heapq.heappush(debtors_heap, (-rem_debt, debtor))

        if creditors_heap or debtors_heap:
            raise RuntimeError("Unsettled balances remain after greedy matching.")

        return settlements

    def save_json(self, file_path: str | Path) -> Path:
        """Persist all groups and paise-denominated expenses to a JSON file."""
        target = Path(file_path)
        payload = {"groups": self.groups}
        target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return target

    def load_json(self, file_path: str | Path) -> None:
        """Load groups and expenses from a JSON file and validate invariants."""
        source = Path(file_path)
        if not source.exists():
            raise ValueError(f"JSON file '{source}' does not exist.")

        payload = json.loads(source.read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or "groups" not in payload or not isinstance(payload["groups"], dict):
            raise ValueError("Invalid expense JSON format.")

        loaded_groups: dict[str, dict] = {}
        for group_name, group_data in payload["groups"].items():
            members = group_data["members"]
            expenses = group_data["expenses"]
            for exp in expenses:
                if not isinstance(exp["amount_paise"], int) or exp["amount_paise"] <= 0:
                    raise ValueError(f"Invalid amount_paise in group '{group_name}'.")
                if sum(exp["shares_paise"].values()) != exp["amount_paise"]:
                    raise ValueError(f"Shares do not equal expense total in group '{group_name}'.")
            loaded_groups[group_name] = {
                "name": group_data["name"],
                "members": list(members),
                "expenses": list(expenses),
            }

        self.groups = loaded_groups
        for group_name in self.groups:
            self.compute_balances(group_name)


# ----------------------------------------------------------------------
# Formatting Helpers
# ----------------------------------------------------------------------


def print_balances(group_name: str, balances: dict[str, int]) -> None:
    """Display each member's net balance."""
    print(f"\n--- Net Balances: {group_name} ---")
    print(f"{'Member':<18} {'Balance':>14}  {'Status'}")
    print("-" * 48)
    for member, bal in balances.items():
        if bal > 0:
            status = "Receives"
        elif bal < 0:
            status = "Owes"
        else:
            status = "Settled"
        print(f"{member:<18} {paise_to_rupees_str(bal):>14}  {status}")
    print("-" * 48)
    print(f"Sum of balances: {paise_to_rupees_str(sum(balances.values()))}")


def print_settlements(group_name: str, settlements: list[dict]) -> None:
    """Display suggested greedy settlements."""
    print(f"\n--- Suggested Settlements: {group_name} ---")
    if not settlements:
        print("Everyone is already settled!")
        return

    for idx, tx in enumerate(settlements, start=1):
        print(f"{idx}. {tx['from']} pays {tx['to']} {tx['amount_display']}")


# ----------------------------------------------------------------------
# Automated Tests & Demo
# ----------------------------------------------------------------------


def run_tests() -> None:
    """Run unit and integration tests for Practical 9."""
    splitter = ExpenseSplitter()

    # 1. REQUIRED TEST CASE: A pays Rs 900 for A, B and C -> B and C each pay A Rs 300
    splitter.create_group("Trip", ["A", "B", "C"])
    splitter.add_equal_expense("Trip", "Hotel", paid_by="A", amount_rupees=900, participants=["A", "B", "C"])
    balances = splitter.compute_balances("Trip")
    assert balances == {"A": 60000, "B": -30000, "C": -30000}
    assert sum(balances.values()) == 0

    settlements = splitter.suggest_settlements("Trip")
    assert len(settlements) == 2
    assert {(s["from"], s["to"], s["amount_paise"]) for s in settlements} == {
        ("B", "A", 30000),
        ("C", "A", 30000),
    }

    # 2. Leftover paise handling (Rs 100 / 3 = 33.34, 33.33, 33.33 -> sum = 10000 paise)
    splitter.create_group("Lunch", ["P1", "P2", "P3"])
    exp = splitter.add_equal_expense("Lunch", "Pizza", paid_by="P1", amount_rupees="100.00")
    assert sum(exp["shares_paise"].values()) == 10000
    assert sorted(exp["shares_paise"].values(), reverse=True) == [3334, 3333, 3333]
    lunch_balances = splitter.compute_balances("Lunch")
    assert sum(lunch_balances.values()) == 0
    lunch_settlements = splitter.suggest_settlements("Lunch")
    assert sum(s["amount_paise"] for s in lunch_settlements) == 6666

    # 3. Custom split validation (must equal total)
    splitter.create_group("Dinner", ["Alice", "Bob", "Charlie", "Dave"])
    try:
        splitter.add_custom_expense(
            "Dinner",
            "Bad Split",
            paid_by="Alice",
            amount_rupees=500,
            custom_shares_rupees={"Alice": 200, "Bob": 200, "Charlie": 50},
        )
        raise AssertionError("Expected mismatched custom shares to fail.")
    except ValueError:
        pass

    # Multi-expense group + greedy settlement check
    splitter.add_custom_expense(
        "Dinner",
        "Mains",
        paid_by="Alice",
        amount_rupees="1000.50",
        custom_shares_rupees={"Alice": "250.50", "Bob": "300.00", "Charlie": "250.00", "Dave": "200.00"},
    )
    splitter.add_equal_expense("Dinner", "Cab", paid_by="Bob", amount_rupees=400, participants=["Bob", "Charlie"])
    dinner_balances = splitter.compute_balances("Dinner")
    assert sum(dinner_balances.values()) == 0
    # Alice: +100050 - 25050 = +75000
    # Bob: +40000 - 30000 - 20000 = -10000
    # Charlie: -25000 - 20000 = -45000
    # Dave: -20000
    assert dinner_balances == {"Alice": 75000, "Bob": -10000, "Charlie": -45000, "Dave": -20000}

    dinner_settlements = splitter.suggest_settlements("Dinner")
    # Apply settlements and verify everyone reaches 0
    settled = dict(dinner_balances)
    for tx in dinner_settlements:
        settled[tx["from"]] += tx["amount_paise"]
        settled[tx["to"]] -= tx["amount_paise"]
    assert all(v == 0 for v in settled.values())
    assert len(dinner_settlements) == 3  # 3 debtors paying 1 creditor in 3 transfers

    # 4. JSON save and load roundtrip (in temp dir so no files are left behind)
    with tempfile.TemporaryDirectory() as tmpdir:
        json_path = Path(tmpdir) / "expenses.json"
        splitter.save_json(json_path)

        reloaded = ExpenseSplitter()
        reloaded.load_json(json_path)
        assert reloaded.compute_balances("Trip") == balances
        assert reloaded.compute_balances("Lunch") == lunch_balances
        assert reloaded.compute_balances("Dinner") == dinner_balances
        assert reloaded.suggest_settlements("Trip") == settlements

    print("All Practical 9 expense splitter tests passed!")


def run_demo() -> None:
    """Demonstrate group creation, equal/custom splits, balances, greedy settlement, and JSON save."""
    splitter = ExpenseSplitter()
    splitter.create_group("GoaTrip", ["A", "B", "C"])
    splitter.add_equal_expense("GoaTrip", "Resort Stay", paid_by="A", amount_rupees=900)
    print_balances("GoaTrip", splitter.compute_balances("GoaTrip"))
    print_settlements("GoaTrip", splitter.suggest_settlements("GoaTrip"))

    splitter.create_group("Roommates", ["Ananya", "Rohan", "Kabir", "Meera"])
    splitter.add_equal_expense("Roommates", "Electricity (Rs 100 / 3)", paid_by="Ananya", amount_rupees=100, participants=["Ananya", "Rohan", "Kabir"])
    splitter.add_custom_expense(
        "Roommates",
        "Groceries",
        paid_by="Rohan",
        amount_rupees=1250,
        custom_shares_rupees={"Ananya": 350, "Rohan": 400, "Kabir": 250, "Meera": 250},
    )
    print_balances("Roommates", splitter.compute_balances("Roommates"))
    print_settlements("Roommates", splitter.suggest_settlements("Roommates"))

    with tempfile.TemporaryDirectory() as tmpdir:
        saved_path = splitter.save_json(Path(tmpdir) / "demo_expenses.json")
        print(f"\nVerified JSON serialization ({saved_path.stat().st_size} bytes in temp dir).")


def interactive_cli(default_json_path: str | Path) -> None:
    """Run an interactive terminal menu for the Expense Splitter."""
    menu = (
        "\n--- Expense Splitter ---\n"
        "1. Create Group\n"
        "2. List Groups\n"
        "3. Add Equal-Split Expense\n"
        "4. Add Custom-Split Expense\n"
        "5. Show Balances\n"
        "6. Suggest Settlements\n"
        "7. Save Data to JSON\n"
        "8. Load Data from JSON\n"
        "9. Run Built-in Tests\n"
        "0. Exit"
    )

    splitter = ExpenseSplitter()
    json_path = Path(default_json_path)

    while True:
        print(menu)
        choice = input("Select an option: ").strip()

        try:
            if choice == "1":
                name = input("Group Name: ")
                members_raw = input("Members (comma-separated, e.g., A, B, C): ")
                members = [m.strip() for m in members_raw.split(",") if m.strip()]
                group = splitter.create_group(name, members)
                print(f"Created group '{group['name']}' with members: {', '.join(group['members'])}.")

            elif choice == "2":
                groups = splitter.list_groups()
                if not groups:
                    print("No groups created yet.")
                else:
                    for g in groups:
                        grp = splitter.get_group(g)
                        print(f"- {g} ({len(grp['members'])} members, {len(grp['expenses'])} expense(s))")

            elif choice == "3":
                group_name = input("Group Name: ")
                desc = input("Description: ")
                paid_by = input("Paid by: ")
                amount = input("Total Amount (Rs): ")
                part_raw = input("Participants (comma-separated, blank for all members): ").strip()
                participants = [p.strip() for p in part_raw.split(",") if p.strip()] if part_raw else None
                exp = splitter.add_equal_expense(group_name, desc, paid_by, amount, participants=participants)
                print(f"Added Expense #{exp['id']}: {exp['description']} ({paise_to_rupees_str(exp['amount_paise'])}).")

            elif choice == "4":
                group_name = input("Group Name: ")
                group = splitter.get_group(group_name)
                desc = input("Description: ")
                paid_by = input("Paid by: ")
                amount = input("Total Amount (Rs): ")
                shares: dict[str, str] = {}
                print("Enter share in Rs for each member (enter 0 if excluded):")
                for member in group["members"]:
                    share_val = input(f"  {member}: ").strip() or "0"
                    shares[member] = share_val
                exp = splitter.add_custom_expense(group_name, desc, paid_by, amount, shares)
                print(f"Added Expense #{exp['id']}: {exp['description']} ({paise_to_rupees_str(exp['amount_paise'])}).")

            elif choice == "5":
                group_name = input("Group Name: ")
                print_balances(group_name.strip(), splitter.compute_balances(group_name))

            elif choice == "6":
                group_name = input("Group Name: ")
                print_settlements(group_name.strip(), splitter.suggest_settlements(group_name))

            elif choice == "7":
                target = input(f"JSON file path (default {json_path}): ").strip() or str(json_path)
                saved = splitter.save_json(target)
                print(f"Saved data to {saved}.")

            elif choice == "8":
                source = input(f"JSON file path (default {json_path}): ").strip() or str(json_path)
                splitter.load_json(source)
                print(f"Loaded {len(splitter.groups)} group(s) from {source}.")

            elif choice == "9":
                run_tests()

            elif choice == "0":
                print("Goodbye.")
                break

            else:
                print("Invalid choice. Please select a valid option.")

        except ValueError as exc:
            print(f"Error: {exc}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Practical 9: Expense Splitter")
    parser.add_argument(
        "--file",
        default="expenses.json",
        help="Default JSON file path for interactive save/load (default: expenses.json)",
    )
    parser.add_argument("--test", action="store_true", help="Run built-in automated tests and exit")
    parser.add_argument("--demo", action="store_true", help="Run an isolated demonstration and exit")
    args = parser.parse_args()

    if args.test:
        run_tests()
        return

    if args.demo:
        run_tests()
        run_demo()
        return

    interactive_cli(args.file)


if __name__ == "__main__":
    main()
