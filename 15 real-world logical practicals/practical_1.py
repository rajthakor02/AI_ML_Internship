# Simple Library Management System (beginner version)

from datetime import date, timedelta

# ---------- Rules ----------
MAX_BOOKS = 3        # a member can hold at most 3 books
LOAN_DAYS = 14       # free days
FINE_PER_DAY = 5     # Rs per late day


# ---------- Custom errors ----------
class BookNotAvailableError(Exception):
    pass


class LimitExceededError(Exception):
    pass


# ---------- Step 1: the three small classes ----------
class Book:
    def __init__(self, book_id, title, copies):
        self.book_id = book_id
        self.title = title
        self.available = copies          # copies on the shelf


class Member:
    def __init__(self, member_id, name):
        self.member_id = member_id
        self.name = name


class Loan:
    def __init__(self, book, member, issue_date):
        self.book = book
        self.member = member
        self.issue_date = issue_date
        self.return_date = None          # empty until the book comes back
        self.fine = 0

    def due_date(self):
        return self.issue_date + timedelta(days=LOAN_DAYS)

    def calculate_fine(self, return_date):
        days_kept = (return_date - self.issue_date).days
        late_days = days_kept - LOAN_DAYS
        if late_days > 0:
            return late_days * FINE_PER_DAY
        return 0


# ---------- Step 2: the Library class ----------
class Library:
    def __init__(self):
        self.books = []      # list of Book
        self.members = []    # list of Member
        self.loans = []      # list of Loan

    def add_book(self, book_id, title, copies):
        self.books.append(Book(book_id, title, copies))

    def add_member(self, member_id, name):
        self.members.append(Member(member_id, name))

    def find_book(self, book_id):
        for book in self.books:
            if book.book_id == book_id:
                return book
        return None

    def find_member(self, member_id):
        for member in self.members:
            if member.member_id == member_id:
                return member
        return None

    def count_books_held(self, member):
        count = 0
        for loan in self.loans:
            if loan.member == member and loan.return_date is None:
                count += 1
        return count

    def issue_book(self, member_id, book_id, issue_date=None):
        if issue_date is None:
            issue_date = date.today()

        book = self.find_book(book_id)
        member = self.find_member(member_id)
        if book is None or member is None:
            raise ValueError("Book or member not found")

        # Step 3: rules -> raise errors
        if self.count_books_held(member) >= MAX_BOOKS:
            raise LimitExceededError("Member already has 3 books")
        if book.available == 0:
            raise BookNotAvailableError("No copy available")

        book.available -= 1
        self.loans.append(Loan(book, member, issue_date))

    def return_book(self, member_id, book_id, return_date=None):
        if return_date is None:
            return_date = date.today()

        for loan in self.loans:
            same_member = loan.member.member_id == member_id
            same_book = loan.book.book_id == book_id
            if same_member and same_book and loan.return_date is None:
                loan.return_date = return_date
                loan.fine = loan.calculate_fine(return_date)   # Step 4
                loan.book.available += 1
                return loan.fine

        raise ValueError("No such loan found")

    def show_overdue(self):
        today = date.today()
        found = False
        for loan in self.loans:
            if loan.return_date is None and today > loan.due_date():
                print(loan.member.name, "-", loan.book.title,
                      "- due on", loan.due_date())
                found = True
        if not found:
            print("No overdue loans")

    def show_history(self, member_id):
        found = False
        for loan in self.loans:
            if loan.member.member_id == member_id:
                print(loan.book.title, "| issued", loan.issue_date,
                      "| returned", loan.return_date, "| fine Rs", loan.fine)
                found = True
        if not found:
            print("No history")


# ---------- Step 5: the menu ----------
def main():
    lib = Library()

    while True:
        print("\n1. Add book")
        print("2. Add member")
        print("3. Issue book")
        print("4. Return book")
        print("5. Show overdue loans")
        print("6. Show member history")
        print("7. Exit")
        choice = input("Enter choice: ")

        try:
            if choice == "1":
                lib.add_book(int(input("Book id: ")), input("Title: "),
                             int(input("Copies: ")))
            elif choice == "2":
                lib.add_member(int(input("Member id: ")), input("Name: "))
            elif choice == "3":
                lib.issue_book(int(input("Member id: ")), int(input("Book id: ")))
                print("Book issued")
            elif choice == "4":
                fine = lib.return_book(int(input("Member id: ")),
                                       int(input("Book id: ")))
                print("Book returned. Fine: Rs", fine)
            elif choice == "5":
                lib.show_overdue()
            elif choice == "6":
                lib.show_history(int(input("Member id: ")))
            elif choice == "7":
                print("Bye!")
                break
            else:
                print("Wrong choice")
        except (BookNotAvailableError, LimitExceededError, ValueError) as e:
            print("Error:", e)


# ---------- Test case: 20 days -> Rs 30 ----------
def test():
    lib = Library()
    lib.add_book(1, "Python", 1)
    lib.add_member(101, "Riya")
    lib.issue_book(101, 1, date(2026, 1, 1))
    fine = lib.return_book(101, 1, date(2026, 1, 21))   # 20 days later
    print("Fine:", fine)                                # should be 30


if __name__ == "__main__":
    main()