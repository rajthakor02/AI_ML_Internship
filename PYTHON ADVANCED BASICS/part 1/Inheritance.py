class vehical:
    def __init__(self, brand, year):
        self.brand = brand
        self.year = year

    def start(self):
        print(self.brand,"Started")

class Bike(vehical):
    def __init__(self, brand, year, engine_cc):
        super().__init__(brand, year)
        self.engine_cc = engine_cc

    def details(self):
        print(self.brand, self.year, self.engine_cc)

bike = Bike("Yamaha", 2026, 1000 )
bike.start()
bike.details()