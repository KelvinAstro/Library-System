import sqlite3


from datetime import date
from pathlib import Path
from typing import cast


from werkzeug.security import generate_password_hash

from Library_Circulation_System import (Book, BookStatus, HoldRecord,
                                        Librarian, Library, LoanRecord,
                                        Patron, Shelf, User)

SCHEMA = Path(__file__).with_name("schema.sql")
AUTHOR_SEPARATOR = "; "

BookKey = tuple[str, int]

def connect(path: str | Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection

def init_db(path: str | Path) -> None:
    with connect(path) as connection:
        connection.executescript(SCHEMA.read_text())
        connection.execute("INSERT OR IGNORE INTO library_state (id, library_date) " 
                           "VALUES (1, ?)", (date.today().isoformat(),))
    connection.close()

def is_empty(path: str | Path) -> bool:
    with connect(path) as connection:
        number = connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    connection.close()
    return number == 0

def hash_password(pw: str | None) -> str | None:
    if pw is None:
        return None
    if pw.startswith(("scrypt:", "pbkdf2")):
        return pw
    return generate_password_hash(pw)

def _to_date(text: str | None) -> date | None:
    return date.fromisoformat(text) if text else None

def _to_string(day: date | None) -> str | None:
    return day.isoformat() if day else None




def load_library(path: str | Path) -> Library:
    connection = connect(path)
    library = Library()

    state: sqlite3.Row = connection.execute( "SELECT * FROM library_state WHERE id = 1").fetchone()

    library._currentDate = cast(date, _to_date(state["library_date"]))
    library._lastPatronNumber = state["last_patron_number"]
    library._lastNextDayRun = _to_date(state["last_next_day_run"])

    row: sqlite3.Row

    shelves: dict[str, Shelf] = {}
    shelf: Shelf | None

    for row in connection.execute("SELECT * FROM shelves ORDER BY shelf_id"):
        shelf = Shelf(row["shelf_id"])
        shelves[row["shelf_id"]] = shelf
        library.getShelves().append(shelf)

    books: dict[BookKey, Book] = {}
    book: Book

    for row in connection.execute("SELECT * FROM books ORDER BY isbn, copy_number"):
        book = Book(row["isbn"], row["title"], row["authors"].split(AUTHOR_SEPARATOR), row["year"], row["copy_number"])

        book._status = BookStatus(row["status"])
        shelf = shelves.get(row["shelf_id"])

        if shelf is not None:
            shelf.addBook(book)
            book.setShelf(shelf)

        books[(row["isbn"], row["copy_number"])] = book

    users: dict[str, User] = {}
    user: User
    for row in connection.execute("SELECT * FROM users ORDER BY login_id"):
        if row["role"] == "LIBRARIAN":
            user = Librarian(row["login_id"], row["name"])
        else:
            patron = Patron(row["login_id"], row["name"],
                                    row["patron_number"])
            patron._fines = row["fines"]
            user = patron
        user._password = row["password_hash"]
        user._address = row["address"]
        user._phone = row["phone"]
        user._email = row["email"]
        library.addUser(user)
        users[row["login_id"]] = user

    borrower: Patron
    holder: Patron  
    for row in connection.execute("SELECT * FROM loans ORDER BY loan_id"):
        borrower = cast(Patron, users[row["login_id"]])
        book = books[(row["isbn"], row["copy_number"])]
        loan = LoanRecord(borrower, book, cast(date, _to_date(row["loan_date"])))
        loan._dueDate = _to_date(row["due_date"])
        loan._returnDate = _to_date(row["return_date"])
        loan._renewed = bool(row["renewed"])
        borrower._loans.append(loan)
        if loan._returnDate is None:
            book._loanRecord = loan

    for row in connection.execute("SELECT * FROM holds ORDER BY hold_id"):
        holder = cast(Patron, users[row["login_id"]])
        book = books[(row["isbn"], row["copy_number"])]
        hold = HoldRecord(holder, book, cast(date, _to_date(row["hold_date"])))
        hold._callDate = _to_date(row["call_date"])
        holder._holds.append(hold)
        book._holdRecords.append(hold)

    connection.close()
    return library


def save_library(library: Library, path: str | Path) -> None:

    connection = connect(path)
    today = _to_string(library._currentDate)
    try:
        with connection:
            connection.execute("UPDATE library_state SET library_date = ?, "
                         "last_patron_number = ?, last_next_day_run = ? WHERE id = 1",
                         (today, library._lastPatronNumber,
                          _to_string(library._lastNextDayRun)))

            # Books, shelves, loans and holds are rewritten from scratch.
            table: str
            for table in ("holds", "loans", "books", "shelves"):
                connection.execute(f"DELETE FROM {table}")

            book_keys: set[BookKey] = set()
            shelf: Shelf
            for shelf in library.getShelves():
                connection.execute("INSERT INTO shelves (shelf_id, capacity) "
                             "VALUES (?, ?)",
                             (shelf.getShelfID(), shelf.getCapacity()))
            book: Book
            for shelf in library.getShelves():
                for book in shelf.getBooks():
                    connection.execute(
                        "INSERT INTO books (isbn, copy_number, title, authors, "
                        "year, shelf_id, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (book._isbn, book._copyNumber, book._title,
                         AUTHOR_SEPARATOR.join(book._authors), book._year,
                         shelf.getShelfID(), book._status.value))
                    book_keys.add((book._isbn, book._copyNumber))

        
            old_fines: dict[str, float] = {
                row["login_id"]: row["fines"] for row in
                connection.execute("SELECT login_id, fines FROM users")}
            current: set[str] = {user.getloginID() for user in library.users}
            login_id: str
            for login_id in set(old_fines) - current:   # deleted patrons
                connection.execute("DELETE FROM users WHERE login_id = ?",
                             (login_id,))

            user: User
            for user in library.users:
                is_patron = isinstance(user, Patron)
                fines = cast(Patron, user)._fines if is_patron else 0.0
                connection.execute(
                    "INSERT INTO users (login_id, name, password_hash, address, "
                    "phone, email, role, patron_number, fines) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(login_id) DO UPDATE SET name = excluded.name, "
                    "password_hash = excluded.password_hash, "
                    "address = excluded.address, phone = excluded.phone, "
                    "email = excluded.email, role = excluded.role, "
                    "patron_number = excluded.patron_number, "
                    "fines = excluded.fines",
                    (user.getloginID(), user.getName(), hash_password(user._password),
                     user._address, user._phone, user._email,
                     "PATRON" if is_patron else "LIBRARIAN",
                     cast(Patron, user)._patronNumber if is_patron else None, fines))
                user._password = hash_password(user._password)

                change = round(fines - old_fines.get(user.getloginID(), 0.0), 2)
                if is_patron and change:
                    connection.execute(
                        "INSERT INTO fines (login_id, amount, kind, fine_date) "
                        "VALUES (?, ?, ?, ?)",
                        (user.getloginID(), abs(change),
                         "CHARGE" if change > 0 else "PAYMENT", today))

            key: BookKey
            loan: LoanRecord
            hold: HoldRecord
            for user in library.users:
                if not isinstance(user, Patron):
                    continue
                for loan in user._loans:
                    key = (loan._book._isbn, loan._book._copyNumber)
                    if key not in book_keys:   # book was removed
                        continue
                    connection.execute(
                        "INSERT INTO loans (login_id, isbn, copy_number, "
                        "loan_date, due_date, return_date, renewed) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (user.getloginID(), *key, _to_string(loan._loanDate),
                         _to_string(loan._dueDate), _to_string(loan._returnDate),
                         int(loan._renewed)))
                for hold in user._holds:
                    key = (hold._book._isbn, hold._book._copyNumber)
                    if key not in book_keys:
                        continue
                    connection.execute(
                        "INSERT INTO holds (login_id, isbn, copy_number, "
                        "hold_date, call_date) VALUES (?, ?, ?, ?, ?)",
                        (user.getloginID(), *key, _to_string(hold._holdDate),
                         _to_string(hold._callDate)))
    finally:
        connection.close()
