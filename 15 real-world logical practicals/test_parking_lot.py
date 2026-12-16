import unittest
from datetime import datetime, timedelta

from practical_3 import ParkingLot, calculate_fee

START = datetime(2026, 12, 16, 10, 0)


class BillingBoundaries(unittest.TestCase):
    def test_boundary_times(self):
        cases = [
            (timedelta(0), 0),
            (timedelta(minutes=30), 0),
            (timedelta(minutes=30, seconds=1), 1),
            (timedelta(minutes=60), 1),
            (timedelta(minutes=60, seconds=1), 2),
            (timedelta(hours=2), 2),
            (timedelta(hours=24, seconds=1), 25),
        ]
        for stay, hours in cases:
            for kind, rate in (("bike", 10), ("car", 30)):
                with self.subTest(stay=stay, kind=kind):
                    self.assertEqual(calculate_fee(kind, START, START + stay), hours * rate)

    def test_exit_before_entry(self):
        with self.assertRaises(ValueError):
            calculate_fee("car", START, START - timedelta(seconds=1))


class Parking(unittest.TestCase):
    def test_lowest_slot_is_reused(self):
        lot = ParkingLot(3, 3)
        for plate in ("A1", "A2", "A3"):
            lot.park(plate, "car", START)
        lot.remove("A2", START)
        lot.remove("A1", START)
        self.assertEqual(lot.park("B1", "car", START).slot_number, 1)
        self.assertEqual(lot.park("B2", "car", START).slot_number, 2)

    def test_types_use_own_slots_and_full_lot(self):
        lot = ParkingLot(1, 1)
        lot.park("C1", "car", START)
        with self.assertRaises(ValueError):
            lot.park("C2", "car", START)
        self.assertEqual(lot.park("B1", "bike", START).slot_number, 1)

    def test_duplicate_plate(self):
        lot = ParkingLot(2, 2)
        lot.park("MH12 AB 1234", "car", START)
        with self.assertRaises(ValueError):
            lot.park("mh12-ab-1234", "bike", START)

    def test_unknown_plate(self):
        with self.assertRaises(ValueError):
            ParkingLot(1, 1).remove("X1", START)

    def test_daily_earnings_use_exit_date(self):
        lot = ParkingLot(2, 2)
        lot.park("C1", "car", datetime(2026, 12, 16, 23, 0))
        lot.park("B1", "bike", START)
        lot.remove("B1", START + timedelta(hours=1))
        lot.remove("C1", datetime(2026, 12, 17, 0, 30))
        self.assertEqual(lot.daily_earnings(START.date()), 10)
        self.assertEqual(lot.daily_earnings(datetime(2026, 12, 17).date()), 60)


if __name__ == "__main__":
    unittest.main()