# Concepts: OOP, class, object, constructor, methods
class BankAccount:
    def __init__(self,owner,balance=0):
        self.owner = owner
        self.balance = balance
        self.transactions = []

    def deposit(self, amount):
        self.balance += amount

    def withdraw(self, amount):
        if amount <= self.balance:
            self.balance -= amount
        else:
            self.balance += amount

    def show_balance(self):
        print(self.owner,"balance: ",self.balance)

    def show_history(self):
        print("History of transactions.")
        for t in self.transactions:
            print(t["date"], "|", t["type"], "|", t["amount"], "| Balance:", t["balance"])



account = BankAccount("Ravi", 1000)
account.deposit(500)
account.withdraw(300)
account.show_balance()
account.show_history()