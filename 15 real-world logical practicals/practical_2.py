import math


def get_float(prompt):
    while True:
        try:
            amount = float(input(prompt))
        except ValueError:
            print("Enter a valid number.")
            continue

        # float() also accepts "nan" and "inf", so reject them
        if not math.isfinite(amount):
            print("Enter a valid number.")
            continue

        if amount <= 0:
            print("Amount must be greater than zero.")
            continue

        return amount


def get_pin(prompt):
    while True:
        pin = input(prompt).strip()
        if len(pin) == 4 and pin.isdigit():
            return pin
        print("PIN must be exactly 4 digits.")


def create_account(accounts):
    username = input("Choose a username: ").strip().lower()

    if not username:
        print("Username cannot be empty.")
        return

    if username in accounts:
        print("Username already exists.")
        return

    pin = get_pin("Set a 4-digit PIN: ")
    if get_pin("Confirm PIN: ") != pin:
        print("PINs do not match. Account not created.")
        return

    accounts[username] = {"pin": pin, "balance": 0.0, "history": []}
    print("Account created successfully.")


def login(accounts):
    username = input("Username: ").strip().lower()
    pin = input("PIN: ").strip()
    account = accounts.get(username)

    if account is None or account["pin"] != pin:
        print("Wrong username or PIN.")
        return None

    print(f"Welcome, {username}!")
    return account


def deposit(balance, history):
    amount = get_float("Enter how much amount you want to deposit: ")
    balance += amount
    history.append(f"Deposit: +{amount:.2f} | Balance: {balance:.2f}")
    print(f"Deposited: {amount:.2f}")
    return balance


def withdraw(balance, history):
    amount = get_float("Enter how much amount you want to withdraw: ")

    if amount > balance:
        print("Insufficient balance.")
        return balance

    balance -= amount
    history.append(f"Withdraw: -{amount:.2f} | Balance: {balance:.2f}")
    print(f"Withdrawn: {amount:.2f}")
    return balance


def show_balance(balance):
    print(f"Current balance: {balance:.2f}")


def show_history(history):
    print("Transaction history:")
    if not history:
        print("No transactions yet.")
        return

    for item in history:
        print(item)


def account_menu(account):
    menu = (
        "1 Deposit\n"
        "2 Withdraw\n"
        "3 Check Balance\n"
        "4 Logout"
    )

    while True:
        print(menu)
        choice = input("Select the option: ").strip()

        if choice == "1":
            account["balance"] = deposit(account["balance"], account["history"])
        elif choice == "2":
            account["balance"] = withdraw(account["balance"], account["history"])
        elif choice == "3":
            show_balance(account["balance"])
            show_history(account["history"])
        elif choice == "4":
            print("Logged out.")
            break
        else:
            print("Enter valid option.")


def main():
    accounts = {}
    menu = (
        "1 Create Account\n"
        "2 Login\n"
        "3 Exit"
    )

    while True:
        print(menu)
        choice = input("Select the option: ").strip()

        if choice == "1":
            create_account(accounts)
        elif choice == "2":
            account = login(accounts)
            if account:
                account_menu(account)
        elif choice == "3":
            print("Goodbye.")
            break
        else:
            print("Enter valid option.")


if __name__ == "__main__":
    main()


    