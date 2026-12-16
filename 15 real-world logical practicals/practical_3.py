# Parking Lot Management
import heapq
import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta

RATES = {"bike": 10, "car": 30}  # Rs per started hour
FREE_TIME = timedelta(minutes=30)


@dataclass
class Vehicle:
    plate: str
    kind: str  # "bike" or "car"


@dataclass
class Slot:
    number: int
    kind: str
    vehicle: Vehicle | None = None


@dataclass
class Ticket:
    ticket_id: int
    vehicle: Vehicle
    slot_number: int
    entry_time: datetime


def calculate_fee(kind, entry_time, exit_time):
    stay = exit_time - entry_time
    if stay < timedelta(0):
        raise ValueError("Exit time cannot be before entry time.")
    if stay <= FREE_TIME:
        return 0
    # The whole stay is charged, including the first 30 minutes
    hours = math.ceil(stay / timedelta(hours=1))
    return hours * RATES[kind]


def clean_plate(plate):
    # "mh 12-ab 1234" and "MH12AB1234" are the same vehicle
    return "".join(ch for ch in plate.upper() if ch.isalnum())


class ParkingLot:
    def __init__(self, bike_slots, car_slots):
        counts = {"bike": bike_slots, "car": car_slots}
        self.slots = {
            kind: {n: Slot(n, kind) for n in range(1, count + 1)}
            for kind, count in counts.items()
        }
        # Min-heap per vehicle type, so the lowest free slot is always on top
        self.free = {kind: list(slots) for kind, slots in self.slots.items()}
        for heap in self.free.values():
            heapq.heapify(heap)

        self.tickets = {}   # plate -> active Ticket
        self.earnings = {}  # date -> total Rs
        self.next_ticket_id = 1

    def park(self, plate, kind, now=None):
        plate = clean_plate(plate)
        if not plate:
            raise ValueError("Number plate cannot be empty.")
        if kind not in RATES:
            raise ValueError("Vehicle type must be bike or car.")
        if plate in self.tickets:
            raise ValueError(f"{plate} is already parked.")
        if not self.free[kind]:
            raise ValueError(f"No free {kind} slots.")

        number = heapq.heappop(self.free[kind])
        vehicle = Vehicle(plate, kind)
        self.slots[kind][number].vehicle = vehicle

        ticket = Ticket(self.next_ticket_id, vehicle, number, now or datetime.now())
        self.tickets[plate] = ticket
        self.next_ticket_id += 1
        return ticket

    def remove(self, plate, now=None):
        plate = clean_plate(plate)
        if plate not in self.tickets:
            raise ValueError(f"{plate or 'That vehicle'} is not parked here.")

        ticket = self.tickets[plate]
        exit_time = now or datetime.now()
        kind = ticket.vehicle.kind
        fee = calculate_fee(kind, ticket.entry_time, exit_time)

        del self.tickets[plate]
        self.slots[kind][ticket.slot_number].vehicle = None
        heapq.heappush(self.free[kind], ticket.slot_number)

        day = exit_time.date()
        self.earnings[day] = self.earnings.get(day, 0) + fee
        return ticket, exit_time, fee

    def free_slots(self, kind):
        return sorted(self.free[kind])

    def daily_earnings(self, day=None):
        return self.earnings.get(day or date.today(), 0)


def print_ticket(ticket):
    print("\n----- TICKET -----")
    print(f"Ticket no : {ticket.ticket_id}")
    print(f"Plate     : {ticket.vehicle.plate}")
    print(f"Type      : {ticket.vehicle.kind}")
    print(f"Slot      : {ticket.slot_number}")
    print(f"Entry     : {ticket.entry_time:%d-%m-%Y %H:%M}")


def print_bill(ticket, exit_time, fee):
    minutes = int((exit_time - ticket.entry_time).total_seconds() // 60)
    print("\n------ BILL ------")
    print(f"Ticket no : {ticket.ticket_id}")
    print(f"Plate     : {ticket.vehicle.plate}")
    print(f"Slot      : {ticket.slot_number}")
    print(f"Entry     : {ticket.entry_time:%d-%m-%Y %H:%M}")
    print(f"Exit      : {exit_time:%d-%m-%Y %H:%M}")
    print(f"Stay      : {minutes // 60} h {minutes % 60} min")
    print(f"Amount    : Rs {fee}")


def main():
    lot = ParkingLot(bike_slots=10, car_slots=5)
    menu = (
        "\n1 Park Vehicle\n"
        "2 Remove Vehicle\n"
        "3 Show Free Slots\n"
        "4 Today's Earnings\n"
        "5 Exit"
    )

    while True:
        print(menu)
        choice = input("Select the option: ").strip()

        try:
            if choice == "1":
                kind = input("Vehicle type (bike/car): ").strip().lower()
                plate = input("Number plate: ")
                print_ticket(lot.park(plate, kind))
            elif choice == "2":
                print_bill(*lot.remove(input("Number plate: ")))
            elif choice == "3":
                for kind in RATES:
                    free = lot.free_slots(kind)
                    print(f"Free {kind} slots ({len(free)}): {free or 'FULL'}")
            elif choice == "4":
                print(f"Today's earnings: Rs {lot.daily_earnings()}")
            elif choice == "5":
                print("Goodbye.")
                break
            else:
                print("Enter valid option.")
        except ValueError as error:
            print(error)


if __name__ == "__main__":
    main()