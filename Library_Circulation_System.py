from __future__ import annotations

from abc import ABC
from datetime import date, timedelta
from enum import Enum
from typing import Callable, Dict, List, Tuple
import re
import secrets

from werkzeug.security import check_password_hash, generate_password_hash


class BookStatus(Enum):
    ON_SHELF = "ON_SHELF"
    ON_LOAN = "ON_LOAN"
    ON_HOLD = "ON_HOLD"
    ON_LOAN_AND_ON_HOLD = "ON_LOAN_AND_ON_HOLD"
    LOST = "LOST"
    DAMAGED = "DAMAGED"
    IN_REPAIR = "IN_REPAIR"

class ReportType(Enum):
    BORROWED_IN_PERIOD = "BORROWED_IN_PERIOD"
    RETURNED_IN_PERIOD = "RETURNED_IN_PERIOD"
    BOOKS_ON_SHELF = "BOOKS_ON_SHELF"
    BOOKS_ON_HOLD = "BOOKS_ON_HOLD"
    PATRON_INFO = "PATRON_INFO"
    MY_BORROWED_BOOKS = "MY_BORROWED_BOOKS"
    MY_HOLDS = "MY_HOLDS"
    MY_ACCOUNT = "MY_ACCOUNT"

class User(ABC):

    MAX_LOGIN_TRIES = 3

    def __init__(self, loginID: str, name: str):
        self.loginID = loginID
        self.name = name

        self._password = None
        self._address = None
        self._email = None
        self._phone = None

        self._failedLogins: int = 0
        self._locked: bool = False

    def getloginID(self) -> str:
        return self.loginID

    def getName(self) -> str:
        return self.name

    def setName(self, name: str) -> None:
        self.name = name

    def getFirstName(self) -> str:
        return self.name.split()[0] if self.name.strip() else ""

    def getLastName(self) -> str:
        return self.name.split()[-1] if self.name.strip() else ""

    def getRole(self) -> str:
            if isinstance(self, Librarian):
                return "Librarian"
            else:
                return "Patron"

    def getAddress(self) -> str | None:
        return self._address

    def setAddress(self, address: str) -> None:
        self._address = address

    def getPhone(self) -> str | None:
        return self._phone

    def setPhone(self, phone: str) -> None:
        self._phone = phone

    def getEmail(self) -> str | None:
        return self._email

    def setEmail(self, email: str) -> None:
        self._email = email

    def getPassword(self) -> str | None:
        return self._password

    def setPassword(self, password: str) -> None:
        """Store a hash of the password, never the plain text."""
        self._password = generate_password_hash(password)

    def isLocked(self) -> bool:
        return self._locked

    def getFailedLogins(self) -> int:
        return self._failedLogins

    def verifyLogin(self, loginID: str, password: str) -> bool:
        if self._locked or loginID != self.loginID:
            return False
        if self._password is not None and check_password_hash(self._password, password):
            self._failedLogins = 0
            return True
        self.recordFailedLogin()
        return False

    def recordFailedLogin(self) -> bool:
        self._failedLogins += 1
        if self._failedLogins >= self.MAX_LOGIN_TRIES:
            self._locked = True
        return self._locked

    def attemptsLeft(self) -> int:
        return max(0, self.MAX_LOGIN_TRIES - self._failedLogins)

    def resetPassword(self, newPassword: str) -> None:
        self.setPassword(newPassword)
        self.unlock()

    def unlock(self) -> None:
        self._locked = False
        self._failedLogins = 0

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.loginID!r}, {self.name!r})"


class Patron(User):
    MAX_LOANS = 2
    MAX_HOLDS = 2
    FINE_LIMIT = 5.00
    
    def __init__(self, loginID: str, name: str, patronNumber: int):
        super().__init__(loginID, name)
        self._patronNumber = patronNumber
        self._cardNumber = f"P-{100000 + patronNumber}"
        self._fines: float = 0.0
        self._loans: List[LoanRecord] = []
        self._holds: List[HoldRecord] = []

    def getPatronNumber(self) -> int:
        return self._patronNumber

    def getCardNumber(self) -> str:
        return self._cardNumber

    def getFines(self) -> float:
        return self._fines

    def getLoans(self) -> List['LoanRecord']:
        return self._loans

    def getHolds(self) -> List['HoldRecord']:
        return self._holds

    def activeLoans(self) -> List['LoanRecord']:
        return [loan for loan in self._loans if loan.isActive()]

    def canBorrow(self) -> bool:
        return self._fines <= self.FINE_LIMIT and len(self.activeLoans()) < self.MAX_LOANS

    def canPlaceHold(self, isbn: str) -> bool:
        return (self._fines <= self.FINE_LIMIT
                and len(self._holds) < self.MAX_HOLDS
                and len(self.activeLoans()) < self.MAX_LOANS
                and not self.hasBorrowed(isbn)
                and not self.hasHold(isbn))

    def hasBorrowed(self, isbn: str) -> bool:
        return any(loan.getBook().getISBN() == isbn for loan in self.activeLoans())

    def hasHold(self, isbn: str) -> bool:
        return any(hold.getBook().getISBN() == isbn for hold in self._holds)

    def findLoan(self, isbn: str, copyNumber: int) -> LoanRecord | None:
        for loan in self.activeLoans():
            book = loan.getBook()
            if book.getISBN() == isbn and book.getCopyNumber() == copyNumber:
                return loan
        return None

    def addLoan(self, loan: 'LoanRecord') -> None:
        self._loans.append(loan)

    def addHold(self, hold: 'HoldRecord') -> None:
        self._holds.append(hold)

    def removeHold(self, hold: 'HoldRecord') -> None:
        if hold in self._holds:
            self._holds.remove(hold)

    def addFine(self, amount: float) -> None:
        if amount < 0:
            raise ValueError("A fine cannot be negative.")
        self._fines = round(self._fines + amount, 2)

    def payFine(self, amount: float) -> float:
        if amount <= 0:
            raise ValueError("The payment amount must be greater than $0.00.")
        applied = min(self._fines, amount)
        self._fines = round(self._fines - applied, 2)
        return round(amount - applied, 2)



class Librarian(User):
    def __init__(self, loginID: str, name: str):
        super().__init__(loginID, name)

        self._patronAccount: Patron | None = None

    def getRole(self) -> str:
        return "librarian"

    def getPatronAccount(self) -> Patron | None:
        return self._patronAccount

    def setPatronAccount(self, patron: Patron) -> None:
        self._patronAccount = patron

    def isPatron(self) -> bool:
        return self._patronAccount is not None




class Book:
    def __init__(self, isbn: str, title: str, authors: List[str], year: int, copyNumber: int):
        self._isbn = isbn
        self._title = title
        self._authors = authors
        self._year = year
        self._copyNumber = copyNumber

        self._status: BookStatus = BookStatus.ON_SHELF
        self._shelf: Shelf | None = None
        self._loanRecord: LoanRecord | None = None
        self._holdRecords: List[HoldRecord] = []

    def getISBN(self) -> str:
        return self._isbn

    def getTitle(self) -> str:
        return self._title

    def setTitle(self, title: str) -> None:
        self._title = title

    def getAuthors(self) -> List[str]:
        return self._authors

    def setAuthors(self, authors: List[str]) -> None:
        self._authors = authors

    def getYear(self) -> int:
        return self._year

    def setYear(self, year: int) -> None:
        self._year = year

    def getCopyNumber(self) -> int:
        return self._copyNumber

    def getStatus(self) -> BookStatus:
        return self._status 

    def setStatus(self, status: BookStatus) -> None:
        self._status = status

    def getShelf(self) -> Shelf | None:
        return self._shelf

    def setShelf(self, shelf: Shelf | None) -> bool:
        """Move this book to shelf. The shelf decides: Flase if it refuses"""
        if shelf is self._shelf:
            return False
        if shelf is None:
            if self._shelf is not None:
                self._shelf.removeBook(self)
                return True
        return shelf.addBook(self)

    def getCurrentLoan(self) -> LoanRecord | None:
        return self._loanRecord

    def setCurrentLoan(self, loan: 'LoanRecord') -> None:
        self._loanRecord = loan

    def getHolds(self) -> List['HoldRecord']:
        return self._holdRecords

    def setHolds(self, holds: List['HoldRecord']) -> None:
        self._holdRecords = holds

    def isHeldBy(self, patron: Patron) -> bool:
        return any(h.getPatron() is patron for h in self._holdRecords)

    def matches(self, title: str, author: str, fromYear: int, toYear: int) -> bool:
        if title and title.lower() not in self._title.lower():
            return False
        if author and not any(author.lower() in a.lower() for a in self._authors):
            return False
        if fromYear and self._year < fromYear:
            return False
        if toYear and self._year > toYear:
            return False
        return True

    def conflictsWith(self, other: 'Book') -> bool:
        """Returns True if these details differ from this copy's details, indicating a conflict."""
        return (other._title != self._title
                or other._authors != self._authors
                or other._year != self._year)

    def __eq__(self, other: Book) -> bool:
        if not isinstance(other, Book):
            return NotImplemented
        return (self._isbn == other._isbn
                and self._copyNumber == other._copyNumber)

    def __hash__(self) -> int:
        return hash((self._isbn, self._copyNumber))


class Shelf:
    MAX_CAPACITY = 50

    def __init__(self, shelfID: str):
        if not isinstance(shelfID, str) or not shelfID.strip():
            raise ValueError('Shelf ID is required.')
        self._shelfID = shelfID.strip()
        self._books: list[Book] = []

    def getShelfID(self) -> str:
        return self._shelfID

    def getCapacity(self) -> int:
        return self.MAX_CAPACITY

    def getBooks(self) -> List[Book]:
        return self._books

    def getBookCount(self) -> int:
        return len(self._books)

    def isFull(self) -> bool:
        return len(self._books) >= self.MAX_CAPACITY

    def addBook(self, book: Book) -> bool:
        if book in self._books:
            return False
        if self.isFull():
            return False
        old = book._shelf
        if old is not None and not old.removeBook(book):
            raise RuntimeError(f"Book {book.getISBN()} copy {book.getCopyNumber()} "
                               f"said it was on shelf {old.getShelfID()} but wasn't")
        self._books.append(book)
        book._shelf = self
        return True


    def removeBook(self, book: Book) -> bool:
        if book not in self._books:
            return False
        self._books.remove(book)
        if book._shelf is self:
            book._shelf = None
        return True


class LoanRecord:
    LOAN_DAYS = 14
    DAILY_FINE = 1.00

    def __init__(self, patron: Patron, book: Book, loanDate: date):
        self._patron = patron
        self._book = book
        self._loanDate = loanDate
        self._dueDate = loanDate + timedelta(days=self.LOAN_DAYS)
        self._returnDate: date | None = None
        self._renewed = False

    def getPatron(self) -> Patron:
        return self._patron

    def getBook(self) -> Book:
        return self._book

    def getLoanDate(self) -> date:
        return self._loanDate

    def getBorrowDate(self) -> date:
        return self._loanDate

    def getDueDate(self) -> date:
        return self._dueDate

    def getReturnDate(self) -> date | None:
        return self._returnDate

    def isActive(self) -> bool:
        return self._returnDate is None

    def isRenewed(self) -> bool:
        return self._renewed

    def daysLate(self, today: date) -> int:
        end = self._returnDate if self._returnDate is not None else today
        return max(0, (end - self._dueDate).days)

    def calculateFine(self, today: date) -> float:
        return self.daysLate(today) * self.DAILY_FINE

    def isOverdue(self, today: date) -> bool:
        return self.isActive() and self.daysLate(today) > 0

    def close(self, returnDate: date) -> None:
        if returnDate < self._loanDate:
            raise ValueError('Return date cannot precede loan date.')
        if self.isActive():
            self._returnDate = returnDate

    def renew(self) -> bool:
        if not self.isActive() or self._renewed or self._book.getHolds():
            return False
        self._dueDate += timedelta(days=self.LOAN_DAYS)
        self._renewed = True
        return True



class HoldRecord:
    HOLD_DAYS = 3

    def __init__(self, patron: Patron, book: Book, holdDate: date):
        self._patron = patron
        self._book = book
        self._holdDate = holdDate
        self._callDate: date | None = None

    def getPatron(self) -> Patron:
        return self._patron

    def getBook(self) -> Book:
        return self._book

    def getHoldDate(self) -> date:
        return self._holdDate

    def getCallDate(self) -> date | None:
        return self._callDate

    def recordCall(self, callDate: date) -> None:
        if callDate < self._holdDate:
            raise ValueError('Call date cannot precede hold date.')
        if self._callDate is None:
            self._callDate = callDate

    def getExpirationDate(self) -> date | None:
        """The last day the patron can pick the book up, or None if no call yet."""
        if self._callDate is None:
            return None
        return self._callDate + timedelta(days=self.HOLD_DAYS)

    def isExpired(self, today: date) -> bool:
        expirationDate: date | None = self.getExpirationDate()
        return expirationDate is not None and today > expirationDate



class Library:
    def __init__(self, startDate: date | None = None):
        self._currentDate: date = startDate or date.today()
        self._shelves: List[Shelf] = []
        self.users: List[User] = []
        self._lastPatronNumber: int = 0
        self._lastNextDayRun: date | None = None

    def getCurrentDate(self) -> date:
        return self._currentDate

    def setCurrentDate(self, currentDate: date) -> None:
        self._currentDate = currentDate

    def advanceDate(self) -> None:
        self._currentDate += timedelta(days=1)

    def hasRunNextDayToday(self, today: date | None = None) -> bool:
        return self._lastNextDayRun == (today or date.today())

    def recordNextDayRun(self, today: date | None = None) -> None:
        self._lastNextDayRun = today or date.today()

    def getShelves(self) -> List[Shelf]:
        return self._shelves

    def addShelf(self, shelf: Shelf) -> None:
        if self.findShelf(shelf.getShelfID()) is not None:
            raise ValueError(f"Shelf {shelf.getShelfID()} already exists.")
        self._shelves.append(shelf)

    def findShelf(self, shelfID: str) -> Shelf | None:
        return next((shelf for shelf in self._shelves if shelf.getShelfID() == shelfID), None)

    def getUsers(self) -> List[User]:
        return list(self.users)

    def findUser(self, loginID: str) -> User | None:
        return next((user for user in self.users if user.getloginID() == loginID), None)

    def findUserByEmail(self, email: str) -> User | None:
        email = email.strip().lower()
        return next((u for u in self.users if (u.getEmail() or "").lower() == email), None)

    def allPatrons(self) -> List[Patron]:
        return [user for user in self.users if isinstance(user, Patron)]

    def findPatronByCard(self, cardNumber: str) -> Patron | None:
        cardNumber = cardNumber.strip().upper()
        return next((p for p in self.allPatrons() if p.getCardNumber() == cardNumber), None)

    def findPatronsByLastName(self, lastName: str) -> List[Patron]:
        lastName = lastName.strip().lower()
        return sorted((p for p in self.allPatrons() if p.getLastName().lower() == lastName),
                      key=lambda p: p.getName().lower())

    def addUser(self, user: User) -> None:
        if self.findUser(user.getloginID()) is not None:
            raise ValueError(f"Login ID {user.getloginID()} is already taken.")
        self.users.append(user)

    def removeUser(self, user: User) -> None:
        if user in self.users:
            self.users.remove(user)

    def nextPatronNumber(self) -> int:
        self._lastPatronNumber += 1
        return self._lastPatronNumber

    def findBook(self, isbn: str, copyNumber: int) -> Book | None:
        return next((book for shelf in self._shelves for book in shelf.getBooks() if book.getISBN() == isbn and book.getCopyNumber() == copyNumber), None)

    def findCopies(self, isbn: str) -> List[Book]:
        return sorted((b for b in self.allBooks() if b.getISBN() == isbn), key=lambda b: b.getCopyNumber())

    def allBooks(self) -> List[Book]:
        return [book for shelf in self._shelves for book in shelf.getBooks()]

    def nextCopyNumber(self, isbn: str) -> int:
        return max((b.getCopyNumber() for b in self.findCopies(isbn)), default=0) + 1

    def allLoans(self) -> List[LoanRecord]:
        return [loan for p in self.allPatrons() for loan in p.getLoans()]

    def allHolds(self) -> List[HoldRecord]:
        return [hold for p in self.allPatrons() for hold in p.getHolds()]


class ReportGenerator:
    """Builds every report as one plain-text string.
    LibraryController.generateReport() passes the request here; the
    controller decides who may run which report, so this class only
    builds the text."""

    def __init__(self, library: Library) -> None:
        self._library: Library = library

    def generate(self, reportType: ReportType, criteria: str, user: User) -> str:
        """Pick the private method for this ReportType and return its text.
        criteria is "2026-11-01 to 2026-11-20" for a period, a shelfID for
        BOOKS_ON_SHELF, a loginID for BOOKS_ON_HOLD and PATRON_INFO, and
        ignored for the MY_ reports (they use user)."""
        criteria = criteria.strip()

        if reportType in (ReportType.BORROWED_IN_PERIOD,
                          ReportType.RETURNED_IN_PERIOD):
            period: tuple[date, date] | None = self._parsePeriod(criteria)
            if period is None:
                return ("Please give the period as two dates, "
                        "for example 2026-11-01 to 2026-11-20.")
            fromDate: date = period[0]
            toDate: date = period[1]
            if reportType == ReportType.BORROWED_IN_PERIOD:
                return self._booksBorrowed(fromDate, toDate)
            return self._booksReturned(fromDate, toDate)

        if reportType == ReportType.BOOKS_ON_SHELF:
            return self._booksOnShelf(criteria)
        if reportType == ReportType.BOOKS_ON_HOLD:
            return self._booksOnHold(criteria)
        if reportType == ReportType.PATRON_INFO:
            return self._patronInfo(criteria)

        patron: Patron | None = self._patronFor(user)
        if patron is None:
            return "This report is only for a patron account."
        if reportType == ReportType.MY_BORROWED_BOOKS:
            return self._myBorrowedBooks(patron)
        if reportType == ReportType.MY_HOLDS:
            return self._myHolds(patron)
        if reportType == ReportType.MY_ACCOUNT:
            return self._myAccount(patron)

        return f"Unknown report type: {reportType}."

    # --- Reports from the design class diagram ---

    def _booksBorrowed(self, fromDate: date, toDate: date) -> str:
        """Books whose loanDate is between fromDate and toDate (inclusive)."""
        title: str = f"Books borrowed from {fromDate} to {toDate}"
        lines: List[str] = []
        # Sorted by loan date, then title, then copy number.
        loansInOrder: List[LoanRecord] = sorted(
            self._library.allLoans(),
            key=lambda loan: (loan.getLoanDate(), loan.getBook().getTitle().lower(),
                              loan.getBook().getCopyNumber()))
        for loan in loansInOrder:
            loanDate: date = loan.getLoanDate()
            if fromDate <= loanDate <= toDate:
                lines.append(f"{self._describeBook(loan.getBook())}, "
                             f"borrowed {loanDate} by "
                             f"{loan.getPatron().getloginID()}")
        return self._buildReport(title, lines, "No books were borrowed in this period.")

    def _booksReturned(self, fromDate: date, toDate: date) -> str:
        """Books whose returnDate is between fromDate and toDate (inclusive)."""
        title: str = f"Books returned from {fromDate} to {toDate}"
        lines: List[str] = []
        # Sorted by return date, then title, then copy number.
        returnedLoans: List[LoanRecord] = sorted(
            (loan for loan in self._library.allLoans() if loan.getReturnDate() is not None),
            key=lambda loan: (loan.getReturnDate(), loan.getBook().getTitle().lower(),
                              loan.getBook().getCopyNumber()))
        for loan in returnedLoans:
            returnDate: date | None = loan.getReturnDate()
            if returnDate is not None and fromDate <= returnDate <= toDate:
                lines.append(f"{self._describeBook(loan.getBook())}, "
                             f"returned {returnDate} by "
                             f"{loan.getPatron().getloginID()}")
        return self._buildReport(title, lines, "No books were returned in this period.")

    def _booksOnShelf(self, shelfID: str) -> str:
        """Every book on one shelf, with its status."""
        shelf: Shelf | None = self._library.findShelf(shelfID)
        if shelf is None:
            return f"No shelf {shelfID}."
        title: str = (f"Books on shelf {shelfID} "
                      f"({shelf.getBookCount()} of {shelf.getCapacity()})")
        lines: List[str] = []
        for book in shelf.getBooks():
            lines.append(f"{self._describeBook(book)} [{book.getStatus().value}]")
        return self._buildReport(title, lines, "The shelf is empty.")

    def _booksOnHold(self, loginID: str) -> str:
        """Books one patron has on hold."""
        patron: Patron | None = self._findPatron(loginID)
        if patron is None:
            return f"No patron with login ID {loginID}."
        title: str = f"Books on hold for {patron.getName()} ({loginID})"
        return self._buildReport(title, self._holdLines(patron),
                                 "This patron has no holds.")

    def _patronInfo(self, loginID: str) -> str:
        """One patron's details, loans, holds and fines."""
        patron: Patron | None = self._findPatron(loginID)
        if patron is None:
            return f"No patron with login ID {loginID}."
        lines: List[str] = [
            f"Name: {patron.getName()}",
            f"Login ID: {patron.getloginID()}",
            f"Patron number: {patron.getPatronNumber()}",
            f"Fines owed: ${patron.getFines():.2f}",
            "Books on loan:",
        ]
        lines.extend(self._indent(self._loanLines(patron), "none"))
        lines.append("Holds:")
        lines.extend(self._indent(self._holdLines(patron), "none"))
        return self._buildReport(f"Patron information for {loginID}", lines, "")

    def _myBorrowedBooks(self, patron: Patron) -> str:
        """The logged-in patron's books on loan now."""
        return self._buildReport("My borrowed books", self._loanLines(patron),
                                 "You have no books on loan.")

    def _myHolds(self, patron: Patron) -> str:
        """The logged-in patron's holds."""
        return self._buildReport("My holds", self._holdLines(patron),
                                 "You have no holds.")

    def _myAccount(self, patron: Patron) -> str:
        """The logged-in patron's account summary."""
        lines: List[str] = [
            f"Name: {patron.getName()}",
            f"Patron number: {patron.getPatronNumber()}",
            f"Books on loan: {len(patron.activeLoans())}",
            f"Holds: {len(patron.getHolds())}",
            f"Fines owed: ${patron.getFines():.2f}",
        ]
        return self._buildReport("My account", lines, "")

    # --- Private helpers (not in the diagram; they only format text) ---

    def _parsePeriod(self, criteria: str) -> tuple[date, date] | None:
        """Turn "2026-11-01 to 2026-11-20" into two dates, or None if bad."""
        parts: List[str] = criteria.split(" to ")
        if len(parts) != 2:
            return None
        try:
            fromDate: date = date.fromisoformat(parts[0].strip())
            toDate: date = date.fromisoformat(parts[1].strip())
        except ValueError:
            return None
        if fromDate > toDate:
            return None
        return (fromDate, toDate)

    def _findPatron(self, loginID: str) -> Patron | None:
        user: User | None = self._library.findUser(loginID)
        return user if isinstance(user, Patron) else None

    def _patronFor(self, user: User) -> Patron | None:
        """The patron account behind user (a librarian may have one too)."""
        if isinstance(user, Patron):
            return user
        if isinstance(user, Librarian):
            return user.getPatronAccount()
        return None

    def _describeBook(self, book: Book) -> str:
        authors: str = ", ".join(book.getAuthors())
        return (f"{book.getISBN()} copy {book.getCopyNumber()}: "
                f"{book.getTitle()} by {authors}")

    def _loanLines(self, patron: Patron) -> List[str]:
        lines: List[str] = []
        for loan in patron.activeLoans():
            lines.append(f"{self._describeBook(loan.getBook())}, "
                         f"due {loan.getDueDate()}")
        return lines

    def _holdLines(self, patron: Patron) -> List[str]:
        lines: List[str] = []
        for hold in patron.getHolds():
            callDate: date | None = hold.getCallDate()
            calledText: str = f"called {callDate}" if callDate else "not called yet"
            lines.append(f"{self._describeBook(hold.getBook())}, "
                         f"held {hold.getHoldDate()}, {calledText}")
        return lines

    def _indent(self, lines: List[str], emptyText: str) -> List[str]:
        if not lines:
            return [f"  {emptyText}"]
        return [f"  {line}" for line in lines]

    def _buildReport(self, title: str, lines: List[str], emptyText: str) -> str:
        """Title line, today's date, then one line per item."""
        header: List[str] = [title, f"Date: {self._library.getCurrentDate()}", ""]
        body: List[str] = lines if lines else [emptyText]
        return "\n".join(header + body)


PATRON_REPORTS = {ReportType.MY_BORROWED_BOOKS, ReportType.MY_HOLDS, ReportType.MY_ACCOUNT}
EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
PHONE_PATTERN = re.compile(r"^\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}$")
MONEY_PATTERN = re.compile(r"^\$?\d{1,7}(\.\d{1,2})?$")


class LibraryController:
    CASH_MAX = 500.00

    def __init__(self, library: Library):
        self._library = library
        self._reportGenerator = ReportGenerator(library)

        self._currentUser: User | None = None
        self.lastMessage: str | None = None
        self.sentEmails: List[tuple[str, str, str]] = []

    def _fail(self, message: str) -> bool:
        self.lastMessage = message
        return False

    def _ok(self, message: str) -> bool:
        self.lastMessage = message
        return True

    @staticmethod
    def _validateEntry(text) -> bool:
        return text is not None and str(text).strip() != ""

    def _isLibrarian(self) -> bool:
        return isinstance(self._currentUser, Librarian)

    def _currentPatron(self) -> Patron | None:
        return self._currentUser if isinstance(self._currentUser, Patron) else None

    def _requireLibrarian(self) -> bool:
        if self._currentUser is None:
            return self._fail("Please log in first.")
        if not self._isLibrarian():
            return self._fail("Access denied: this is a librarian-only function.")
        return True

    def _requirePatron(self) -> Patron | None:
        if self._currentUser is None:
            self._fail("Please log in first.")
            return None
        patron = self._currentPatron()
        if patron is None:
            self._fail("This function is for patrons. Librarians use the 'for patron' version.")
        return patron

    def _today(self) -> date:
        return self._library.getCurrentDate()

    def _findCopy(self, isbn: str, copyNumber) -> Book | None:
        if not self._validateEntry(isbn) or not self._validateEntry(copyNumber):
            self._fail("Enter the ISBN and copy number. Blank or space-only entries are not accepted.")
            return None
        try:
            copyNumber = int(str(copyNumber).strip())
        except ValueError:
            self._fail(f"Copy number '{copyNumber}' must be a whole number.")
            return None
        book = self._library.findBook(str(isbn).strip(), copyNumber)
        if book is None:
            self._fail(f"No book with ISBN {str(isbn).strip()}, copy {copyNumber} is in the collection.")
        return book

    def login(self, loginID: str, password: str) -> bool:
        if not self._validateEntry(loginID) or not password:
            return self._fail("Enter both a username and a password.")
        user = self._library.findUser(loginID.strip())
        if user is None:
            return self._fail(f"Invalid username: '{loginID.strip()}' was not found.")
        if user.isLocked():
            return self._fail("This account is locked after 3 failed attempts. Use 'Forgot password' or see a librarian.")
        if user.verifyLogin(loginID.strip(), password):
            self._currentUser = user
            return self._ok(f"Welcome, {user.getFirstName()}.")
        if user.isLocked():
            return self._fail("Wrong password. The account is now locked after 3 failed attempts.")
        left = user.attemptsLeft()
        return self._fail(f"Wrong password. {left} attempt{'s' if left != 1 else ''} left before the account is locked.")

    def logout(self) -> None:
        self._currentUser = None
        self.lastMessage = "You have been logged out."

    def getCurrentUser(self) -> User | None:
        return self._currentUser

    def recoverUsername(self, email: str) -> bool:
        if not self._validateEntry(email):
            return self._fail("Enter the email address on your account.")
        if not EMAIL_PATTERN.match(email.strip()):
            return self._fail(f"'{email.strip()}' is not a valid email address.")
        user = self._library.findUserByEmail(email)
        if user is not None:
            self.sentEmails.append((user.getEmail(), "Your LCS username", f"Your username is {user.getloginID()}."))
        return self._ok("If that email is on file, the username has been sent to it.")

    def resetPassword(self, loginID: str, email: str) -> bool:
        if not self._validateEntry(loginID) or not self._validateEntry(email):
            return self._fail("Enter both your username and email address.")
        user = self._library.findUser(loginID.strip())
        if user is not None and (user.getEmail() or "").lower() == email.strip().lower():
            temp = "Tmp-" + secrets.token_hex(3)
            user.resetPassword(temp)
            self.sentEmails.append((user.getEmail(), "LCS password reset", f"Your temporary password is {temp}."))
        return self._ok("If the username and email match an account, a temporary password has been sent.")

    def borrowBook(self, isbn: str, copyNumber: int) -> bool:
        patron = self._requirePatron()
        return False if patron is None else self._borrowFor(patron, isbn, copyNumber)

    def borrowForPatron(self, patronID: str, isbn: str, copyNumber: int) -> bool:
        if not self._requireLibrarian():
            return False
        patron = self.findPatron(patronID)
        return False if patron is None else self._borrowFor(patron, isbn, copyNumber)

    def _borrowFor(self, patron: Patron, isbn: str, copyNumber: int) -> bool:
        book = self._findCopy(isbn, copyNumber)
        if book is None:
            return False
        status = book.getStatus()
        if status in (BookStatus.ON_LOAN, BookStatus.ON_LOAN_AND_ON_HOLD):
            return self._fail(f"'{book.getTitle()}' copy {book.getCopyNumber()} is already checked out. You can place a hold instead.")
        if status == BookStatus.ON_HOLD and not book.isHeldBy(patron):
            return self._fail(f"'{book.getTitle()}' copy {book.getCopyNumber()} is on hold for another patron.")
        if status in (BookStatus.LOST, BookStatus.DAMAGED, BookStatus.IN_REPAIR):
            return self._fail(f"'{book.getTitle()}' copy {book.getCopyNumber()} is {status.value} and cannot be borrowed.")
        if patron.getFines() > Patron.FINE_LIMIT:
            return self._fail(f"No borrow: unpaid fines of ${patron.getFines():.2f} are over the ${Patron.FINE_LIMIT:.2f} limit.")
        if len(patron.activeLoans()) >= Patron.MAX_LOANS:
            return self._fail(f"{patron.getName()} already has {Patron.MAX_LOANS} books checked out.")

        if status == BookStatus.ON_HOLD:
            for hold in [h for h in book.getHolds() if h.getPatron() is patron]:
                book.getHolds().remove(hold)
                patron.removeHold(hold)

        loan = LoanRecord(patron, book, self._today())
        patron.addLoan(loan)
        book.setCurrentLoan(loan)
        book.setStatus(BookStatus.ON_LOAN)
        return self._ok(f"'{book.getTitle()}' copy {book.getCopyNumber()} checked out to {patron.getName()}. "
                        f"Due back {loan.getDueDate():%b %d, %Y}.")

    def returnBook(self, isbn: str, copyNumber: int) -> bool:
        if self._currentUser is None:
            return self._fail("Please log in first.")
        book = self._findCopy(isbn, copyNumber)
        if book is None:
            return False
        loan = book.getCurrentLoan()
        if loan is None or not loan.isActive():
            return self._fail(f"'{book.getTitle()}' copy {book.getCopyNumber()} is not checked out.")
        patron = loan.getPatron()
        if not self._isLibrarian() and patron is not self._currentUser:
            return self._fail("This book is not checked out to you.")

        today = self._today()
        fine = loan.calculateFine(today)
        days = loan.daysLate(today)
        loan.close(today)
        book.setCurrentLoan(None)
        if fine > 0:
            patron.addFine(fine)

        holds = book.getHolds()
        if holds:
            holds[0].recordCall(today)
            book.setStatus(BookStatus.ON_HOLD)
            note = f" On hold: call {holds[0].getPatron().getName()} (call date recorded)."
        else:
            book.setStatus(BookStatus.ON_SHELF)
            note = ""

        message = f"'{book.getTitle()}' copy {book.getCopyNumber()} returned by {patron.getName()}.{note}"
        if fine > 0:
            message += f" Late fee: ${fine:.2f} ({days} day{'s' if days != 1 else ''} late)."
        if patron.getFines() > 0:
            message += f" Unpaid fine warning: {patron.getName()} now owes ${patron.getFines():.2f}"
            message += ", so borrowing is blocked." if patron.getFines() > Patron.FINE_LIMIT else "."
        return self._ok(message)

    def renewBook(self, isbn: str, copyNumber: int) -> bool:
        patron = self._requirePatron()
        if patron is None:
            return False
        book = self._findCopy(isbn, copyNumber)
        if book is None:
            return False
        loan = patron.findLoan(book.getISBN(), book.getCopyNumber())
        if loan is None:
            return self._fail("This book is not checked out to you.")
        if book.getHolds():
            return self._fail("Cannot renew: another patron has placed a hold on this book.")
        if not loan.renew():
            return self._fail("Cannot renew: this loan has already been renewed once.")
        return self._ok(f"Renewed. New due date: {loan.getDueDate():%b %d, %Y}.")

    def placeHold(self, isbn: str) -> bool:
        patron = self._requirePatron()
        if patron is None:
            return False
        if not self._validateEntry(isbn):
            return self._fail("Enter the ISBN of the book. Blank or space-only entries are not accepted.")
        isbn = isbn.strip()
        copies = self._library.findCopies(isbn)
        if not copies:
            return self._fail(f"No book with ISBN {isbn} is in the collection.")
        title = copies[0].getTitle()
        if patron.hasBorrowed(isbn):
            return self._fail(f"You already have '{title}' checked out.")
        if patron.hasHold(isbn):
            return self._fail(f"You already have a hold on '{title}'.")
        if any(c.getStatus() == BookStatus.ON_SHELF for c in copies):
            return self._fail(f"'{title}' is on the shelf. Borrow it instead of placing a hold.")
        if len(patron.getHolds()) >= Patron.MAX_HOLDS:
            return self._fail(f"You already have {Patron.MAX_HOLDS} books on hold.")
        if patron.getFines() > Patron.FINE_LIMIT:
            return self._fail(f"Cannot place a hold: unpaid fines of ${patron.getFines():.2f} are over the limit.")
        if len(patron.activeLoans()) >= Patron.MAX_LOANS:
            return self._fail(f"Cannot place a hold: you already have {Patron.MAX_LOANS} books checked out.")
        candidates = [c for c in copies if c.getStatus() == BookStatus.ON_LOAN]
        if not candidates:
            return self._fail(f"Every copy of '{title}' is already on hold or unavailable.")
        book = min(candidates, key=lambda c: c.getCurrentLoan().getDueDate())
        hold = HoldRecord(patron, book, self._today())
        book.getHolds().append(hold)
        patron.addHold(hold)
        book.setStatus(BookStatus.ON_LOAN_AND_ON_HOLD)
        return self._ok(f"Hold placed on '{title}' copy {book.getCopyNumber()}, due back "
                        f"{book.getCurrentLoan().getDueDate():%b %d, %Y}.")

    def searchBooks(self, title: str, author: str, fromYear: int, toYear: int) -> List[Book]:
        if not self._validateEntry(title) and not self._validateEntry(author):
            self._fail("Enter a title or an author.")
            return []
        found = [b for b in self._library.allBooks()
                 if b.matches((title or "").strip(), (author or "").strip(), fromYear, toYear)]
        found.sort(key=lambda b: (b.getTitle().lower(), b.getCopyNumber()))
        self.lastMessage = f"{len(found)} cop{'y' if len(found) == 1 else 'ies'} found." if found else "No books found."
        return found

    def searchBooksBy(self, field: str, term: str, sortBy: str = "title") -> List[Book]:
        if not self._validateEntry(term):
            self._fail("Enter a search term. Blank or space-only searches are not accepted.")
            return []
        term = term.strip().lower()
        tests = {"isbn": lambda b: b.getISBN().replace("-", "") == term.replace("-", ""),
                 "title": lambda b: term in b.getTitle().lower(),
                 "author": lambda b: any(term in a.lower() for a in b.getAuthors())}
        if field not in tests:
            self._fail(f"Unknown search field '{field}'.")
            return []
        keys = {"title": lambda b: b.getTitle().lower(), "author": lambda b: b.getAuthors()[0].split()[-1].lower(),
                "year": lambda b: b.getYear(), "year-desc": lambda b: -b.getYear()}
        found = sorted((b for b in self._library.allBooks() if tests[field](b)),
                       key=lambda b: (keys.get(sortBy, keys["title"])(b), b.getCopyNumber()))
        self.lastMessage = f"{len(found)} cop{'y' if len(found) == 1 else 'ies'} found." if found else f"No books found for {field} = '{term}'."
        return found

    def payFine(self, amount, patronID: str | None = None, confirmDonation: bool = False) -> float | None:
        if self._currentUser is None:
            self._fail("Please log in first.")
            return None
        if self._isLibrarian():
            patron = self.findPatron(patronID or "")
        else:
            patron = self._currentPatron()
        if patron is None:
            return None
        text = "" if amount is None else str(amount).strip()
        if not text:
            self._fail("No amount entered. Enter the cash amount received, for example 1.80.")
            return None
        if not MONEY_PATTERN.match(text):
            self._fail(f"Invalid amount: '{text}' is not a dollar amount. Use digits with up to two decimals.")
            return None
        value = float(text.replace("$", ""))
        if value <= 0:
            self._fail("The payment amount must be greater than $0.00.")
            return None
        if patron.getFines() <= 0:
            self._fail(f"{patron.getName()} has no unpaid fines.")
            return None
        if value > self.CASH_MAX:
            self._fail(f"Wrong amount? ${value:,.2f} is over the ${self.CASH_MAX:,.2f} cash limit for one payment. No payment was recorded.")
            return None
        if value > patron.getFines() and not confirmDonation:
            self._fail(f"${value:.2f} is more than the ${patron.getFines():.2f} owed. Confirm to record the extra as a donation.")
            return None
        donation = patron.payFine(value)
        message = f"Payment of ${value:.2f} accepted. Remaining balance: ${patron.getFines():.2f}."
        if donation:
            message += f" ${donation:.2f} recorded as a donation."
        self.lastMessage = message
        return patron.getFines()

    def nextDay(self) -> bool:
        if not self._requireLibrarian():
            return False
        if self._library.hasRunNextDayToday():
            return self._fail("Next-day was already run today. Running it again would advance the library date twice.")
        self._library.advanceDate()
        today = self._today()
        expired = 0
        for hold in self._library.allHolds():
            if hold.isExpired(today):
                book = hold.getBook()
                book.getHolds().remove(hold)
                hold.getPatron().removeHold(hold)
                if book.getStatus() == BookStatus.ON_HOLD:
                    book.setStatus(BookStatus.ON_SHELF)
                elif book.getStatus() == BookStatus.ON_LOAN_AND_ON_HOLD:
                    book.setStatus(BookStatus.ON_LOAN)
                expired += 1
        overdue = sum(1 for loan in self._library.allLoans() if loan.isOverdue(today))
        self._library.recordNextDayRun()
        return self._ok(f"Library date is now {today:%b %d, %Y}. Expired holds removed: {expired}. Overdue books: {overdue}.")

    def addBook(self, isbn: str, title: str, authors: List[str], year: int, shelfID: str) -> bool:
        if not self._requireLibrarian():
            return False
        if not all(self._validateEntry(v) for v in (isbn, title, year, shelfID)) or not authors:
            return self._fail("Please fill in every field.")
        isbn, title = isbn.strip(), title.strip()
        shelf = self._library.findShelf(shelfID.strip())
        if shelf is None:
            return self._fail(f"Shelf {shelfID} does not exist.")
        if shelf.isFull():
            return self._fail(f"Shelf {shelf.getShelfID()} is full ({Shelf.MAX_CAPACITY} books).")
        book = Book(isbn, title, list(authors), int(year), self._library.nextCopyNumber(isbn))
        existing = self._library.findCopies(isbn)
        if existing and existing[0].conflictsWith(book):
            return self._fail(f"ISBN {isbn} is already used for a different title, author, or year.")
        shelf.addBook(book)
        book.setShelf(shelf)
        return self._ok(f"Added '{title}' as copy {book.getCopyNumber()} on shelf {shelf.getShelfID()}.")

    def removeBook(self, isbn: str, copyNumber: int) -> bool:
        if not self._requireLibrarian():
            return False
        book = self._findCopy(isbn, copyNumber)
        if book is None:
            return False
        if book.getCurrentLoan() is not None:
            return self._fail("This copy is checked out. It must be returned before it can be removed.")
        for hold in list(book.getHolds()):
            hold.getPatron().removeHold(hold)
        if book.getShelf() is not None:
            book.getShelf().removeBook(book)
        return self._ok(f"Removed '{book.getTitle()}' copy {book.getCopyNumber()}.")

    def moveBook(self, isbn: str, copyNumber: int, newShelfID: str) -> bool:
        if not self._requireLibrarian():
            return False
        book = self._findCopy(isbn, copyNumber)
        if book is None:
            return False
        if not self._validateEntry(newShelfID):
            return self._fail("Enter the new shelf ID.")
        newShelf = self._library.findShelf(newShelfID.strip())
        if newShelf is None:
            return self._fail(f"Shelf {newShelfID.strip()} does not exist.")
        oldShelf = book.getShelf()
        if newShelf is oldShelf:
            return self._fail(f"The book is already on shelf {newShelf.getShelfID()}.")
        if newShelf.isFull():
            return self._fail(f"Shelf {newShelf.getShelfID()} is full ({Shelf.MAX_CAPACITY} books).")
        if oldShelf is not None:
            oldShelf.removeBook(book)
        newShelf.addBook(book)
        book.setShelf(newShelf)
        return self._ok(f"Moved '{book.getTitle()}' copy {book.getCopyNumber()} to shelf {newShelf.getShelfID()}.")

    def updateBookStatus(self, isbn: str, copyNumber: int, status: BookStatus) -> bool:
        if not self._requireLibrarian():
            return False
        book = self._findCopy(isbn, copyNumber)
        if book is None:
            return False
        allowed = {BookStatus.ON_SHELF, BookStatus.LOST, BookStatus.DAMAGED, BookStatus.IN_REPAIR}
        if status not in allowed:
            return self._fail("Loan and hold statuses are set automatically by borrowing, returning, and holds.")
        if book.getStatus() not in allowed:
            return self._fail(f"This copy is {book.getStatus().value}. Check it in first.")
        old = book.getStatus()
        book.setStatus(status)
        return self._ok(f"Status of '{book.getTitle()}' copy {book.getCopyNumber()} changed from {old.value} to {status.value}.")

    def findPatron(self, cardOrName: str) -> Patron | None:
        if not self._validateEntry(cardOrName):
            self._fail("Enter a library card number or patron name. Blank or space-only entries are not accepted.")
            return None
        text = cardOrName.strip()
        patron = self._library.findPatronByCard(text)
        if patron is None:
            user = self._library.findUser(text)
            patron = user if isinstance(user, Patron) else None
        if patron is None:
            matches = [p for p in self._library.allPatrons() if p.getName().lower() == text.lower()]
            if len(matches) > 1:
                self._fail("More than one patron has that name. Use the library card number.")
                return None
            patron = matches[0] if matches else None
        if patron is None:
            self._fail(f"No patron matches '{text}'.")
        return patron

    def searchPatrons(self, lastName: str) -> List[Patron]:
        if not self._requireLibrarian():
            return []
        if not self._validateEntry(lastName):
            self._fail("Enter a last name to search.")
            return []
        found = self._library.findPatronsByLastName(lastName)
        self.lastMessage = (f"{len(found)} patron{'s' if len(found) != 1 else ''} found." if found
                            else f"Patron does not exist: no patron with last name '{lastName.strip()}'.")
        return found

    def addPatron(self, loginID: str, name: str, password: str | None = None, address: str | None = None,
                  phone: str | None = None, email: str | None = None) -> bool:
        if not self._requireLibrarian():
            return False
        if not self._validateEntry(loginID) or not self._validateEntry(name):
            return self._fail("Login ID and name are required.")
        if self._library.findUser(loginID.strip()) is not None:
            return self._fail(f"Login ID '{loginID.strip()}' is already taken.")
        if phone and not PHONE_PATTERN.match(phone.strip()):
            return self._fail(f"'{phone}' is not a valid 10-digit phone number.")
        if email and not EMAIL_PATTERN.match(email.strip()):
            return self._fail(f"'{email}' is not a valid email address.")
        patron: Patron = Patron(loginID.strip(), name.strip(), self._library.nextPatronNumber())
        if password is not None:
            patron.setPassword(password)
        if address is not None:
            patron.setAddress(address.strip())
        if phone:
            patron.setPhone(phone.strip())
        if email:
            patron.setEmail(email.strip())
        self._library.addUser(patron)
        return self._ok(f"Patron {patron.getName()} added with patron number {patron.getPatronNumber()}, "
                        f"library card {patron.getCardNumber()}.")

    def updatePatron(self, loginID: str, name: str | None = None, address: str | None = None,
                     phone: str | None = None, email: str | None = None) -> bool:
        if not self._requireLibrarian():
            return False
        user = self._library.findUser((loginID or "").strip())
        if not isinstance(user, Patron):
            return self._fail(f"Patron does not exist: '{loginID}'.")
        if name is not None and not self._validateEntry(name):
            return self._fail("Name cannot be blank.")
        if phone is not None and not PHONE_PATTERN.match(phone.strip()):
            return self._fail(f"'{phone}' is not a valid 10-digit phone number.")
        if email is not None and not EMAIL_PATTERN.match(email.strip()):
            return self._fail(f"'{email}' is not a valid email address.")
        if address is not None and not self._validateEntry(address):
            return self._fail("Address cannot be blank.")
        changes = []
        for label, new, get, set_ in (("name", name, user.getName, user.setName), ("address", address, user.getAddress, user.setAddress),
                                      ("phone", phone, user.getPhone, user.setPhone), ("email", email, user.getEmail, user.setEmail)):
            if new is not None and new.strip() != (get() or ""):
                changes.append(f"{label}: {get()} -> {new.strip()}")
                set_(new.strip())
        if not changes:
            return self._fail("No changes were made.")
        return self._ok(f"Patron {user.getName()} updated ({'; '.join(changes)}).")

    def deletePatron(self, loginID: str) -> bool:
        if not self._requireLibrarian():
            return False
        user = self._library.findUser((loginID or "").strip())
        if not isinstance(user, Patron):
            return self._fail(f"Patron does not exist: '{loginID}'.")
        if user.activeLoans():
            return self._fail(f"Cannot delete {user.getName()}: {len(user.activeLoans())} book(s) still checked out.")
        for hold in list(user.getHolds()):
            book = hold.getBook()
            book.getHolds().remove(hold)
            if not book.getHolds():
                if book.getStatus() == BookStatus.ON_LOAN_AND_ON_HOLD:
                    book.setStatus(BookStatus.ON_LOAN)
                elif book.getStatus() == BookStatus.ON_HOLD:
                    book.setStatus(BookStatus.ON_SHELF)
            user.removeHold(hold)
        self._library.removeUser(user)
        return self._ok(f"Patron {user.getName()} ({user.getCardNumber()}) deleted.")

    def generateReport(self, reportType: ReportType, criteria: str) -> str:
        if self._currentUser is None:
            self._fail("Please log in first.")
            return ""
        if not self._isLibrarian() and reportType not in PATRON_REPORTS:
            self._fail("Access denied: this report is for librarians.")
            return ""
        return self._reportGenerator.generate(reportType, criteria, self._currentUser)


MenuItem = Tuple[str, Callable[[], None]]
class LibrarySystem:
    """«boundary» The user interface. Talks only to LibraryController."""

    PATRON_REPORTS: List[ReportType] = [ReportType.MY_BORROWED_BOOKS,
                                        ReportType.MY_HOLDS,
                                        ReportType.MY_ACCOUNT]
    LIBRARIAN_REPORTS: List[ReportType] = [ReportType.BORROWED_IN_PERIOD,
                                           ReportType.RETURNED_IN_PERIOD,
                                           ReportType.BOOKS_ON_SHELF,
                                           ReportType.BOOKS_ON_HOLD,
                                           ReportType.PATRON_INFO]

    def __init__(self, controller: LibraryController) -> None:
        self._controller: LibraryController = controller
        self._running: bool = False

    # ---------------- Operations from the design class diagram ----------------

    def start(self) -> None:
        """Main loop: ask for login, show the menu, run the choice, repeat."""
        self._running = True
        self.showMessage("=== Library Circulation System ===")
        try:
            while self._running:
                if self._controller.getCurrentUser() is None:
                    self._loginScreen()
                else:
                    self.showMenu()
                    choice: str = self.readInput()
                    self._runChoice(choice)
        except (EOFError, KeyboardInterrupt):
            self.showMessage("")
        self.showMessage("Goodbye.")

    def showMenu(self) -> None:
        """Show the menu for the logged-in user (patron or librarian)."""
        menuItems: Dict[str, MenuItem] = self._menuItems()
        userName: str = self._controller.getCurrentUser().getName()
        self.showMessage("")
        self.showMessage(f"--- Main Menu ({userName}) ---")
        for key, (label, _action) in menuItems.items():
            self.showMessage(f"  {key}. {label}")
        self.showMessage("  0. Logout")
        self.showMessage("Choose an option:")

    def readInput(self) -> str:
        """Return what the user typed, without spaces at the ends."""
        return input("> ").strip()

    def showMessage(self, message: str) -> None:
        """Show one message on screen."""
        print(message)

    def showResults(self, results: str) -> None:
        """Show search results (already turned into text)."""
        self.showMessage("--- Search Results ---")
        self.showMessage(results)

    def showReport(self, report: str) -> None:
        """Show a report's text."""
        self.showMessage("--- Report ---")
        self.showMessage(report)

    # ---------------- Private helpers: menu building and input ----------------

    def _menuItems(self) -> Dict[str, MenuItem]:
        """Menu entries for the current user. Librarians also get the patron
        functions, the same as the Flask menu page."""
        patronItems: List[MenuItem] = [
            ("Borrow a Book", self._borrowBook),
            ("Return a Book", self._returnBook),
            ("Put a Book on Hold", self._placeHold),
            ("Renew a Book", self._renewBook),
            ("Search for Books", self._searchBooks),
            ("Pay Overdue Charges", self._payFine),
        ]
        librarianItems: List[MenuItem] = [
            ("Add a Book", self._addBook),
            ("Remove a Book", self._removeBook),
            ("Move a Book", self._moveBook),
            ("Add a Patron", self._addPatron),
            ("Update a Patron", self._updatePatron),
            ("Delete a Patron", self._deletePatron),
            ("Activate Next-Day", self._nextDay),
        ]
        reportItem: MenuItem = ("Print Report", self._printReport)

        allItems: List[MenuItem]
        if isinstance(self._controller.getCurrentUser(), Librarian):
            allItems = librarianItems + patronItems + [reportItem]
        else:
            allItems = patronItems + [reportItem]

        numbered: Dict[str, MenuItem] = {}
        for position, item in enumerate(allItems, start=1):
            numbered[str(position)] = item
        return numbered

    def _runChoice(self, choice: str) -> None:
        """Run the menu entry the user picked."""
        if choice == "0":
            self._controller.logout()
            self.showMessage("You are logged out.")
            return
        menuItems: Dict[str, MenuItem] = self._menuItems()
        if choice not in menuItems:
            self.showMessage("That is not a menu option. Try again.")
            return
        label: str
        action: Callable[[], None]
        label, action = menuItems[choice]
        self.showMessage(f"--- {label} ---")
        try:
            action()
        except NotImplementedError as error:
            self.showMessage(f"Not written yet: {error}")
        except Exception as error:  # show every error, as the Flask app does
            self.showMessage(f"Error ({type(error).__name__}): {error}")

    def _ask(self, prompt: str) -> str:
        """Show a prompt, then read the answer."""
        self.showMessage(prompt)
        return self.readInput()

    def _askNumber(self, prompt: str) -> int:
        """Ask until the user types a whole number."""
        while True:
            answer: str = self._ask(prompt)
            if answer.isdigit():
                return int(answer)
            self.showMessage("Please type a whole number.")

    def _askAmount(self, prompt: str) -> float:
        """Ask until the user types an amount of money above zero."""
        while True:
            answer: str = self._ask(prompt)
            amount: float
            try:
                amount = float(answer)
            except ValueError:
                amount = 0.0
            if amount > 0:
                return amount
            self.showMessage("Please type an amount above zero, for example 2.50.")

    def _showOutcome(self, succeeded: bool) -> None:
        """Show the controller's lastMessage for a bool operation."""
        message: str | None = self._controller.lastMessage
        if message is None:
            message = "Done." if succeeded else "That did not work."
        prefix: str = "OK: " if succeeded else "Refused: "
        self.showMessage(prefix + message)

    def _formatBooks(self, books: List[Book]) -> str:
        """Turn a list of books into lines of text for showResults."""
        if not books:
            return "No books matched."
        lines: List[str] = []
        for book in books:
            authors: str = ", ".join(book.getAuthors())
            shelfID: str = book.getShelf() or "-"
            lines.append(f"{book.getISBN()} copy {book.getCopyNumber()}: "
                         f"{book.getTitle()} by {authors} ({book.getYear()}) "
                         f"[{book.getStatus().value}, shelf {shelfID}]")
        return "\n".join(lines)

    # ---------------- Private helpers: one per use case ----------------

    def _loginScreen(self) -> None:
        """Log In use case. A blank login ID quits the program."""
        self.showMessage("")
        loginID: str = self._ask("Login ID (leave blank to quit):")
        if loginID == "":
            self._running = False
            return
        password: str = self._ask("Password:")
        succeeded: bool = self._controller.login(loginID, password)
        self._showOutcome(succeeded)

    def _borrowBook(self) -> None:
        isbn: str = self._ask("ISBN:")
        copyNumber: int = self._askNumber("Copy number:")
        self._showOutcome(self._controller.borrowBook(isbn, copyNumber))

    def _returnBook(self) -> None:
        isbn: str = self._ask("ISBN:")
        copyNumber: int = self._askNumber("Copy number:")
        self._showOutcome(self._controller.returnBook(isbn, copyNumber))

    def _placeHold(self) -> None:
        isbn: str = self._ask("ISBN:")
        self._showOutcome(self._controller.placeHold(isbn))

    def _renewBook(self) -> None:
        isbn: str = self._ask("ISBN:")
        copyNumber: int = self._askNumber("Copy number:")
        self._showOutcome(self._controller.renewBook(isbn, copyNumber))

    def _searchBooks(self) -> None:
        """Blank title/author and 0 years mean "any"."""
        title: str = self._ask("Title (blank = any):")
        author: str = self._ask("Author (blank = any):")
        fromYear: int = self._askNumber("From year (0 = any):")
        toYear: int = self._askNumber("To year (0 = any):")
        books: List[Book] = self._controller.searchBooks(title, author,
                                                         fromYear, toYear)
        self.showResults(self._formatBooks(books))

    def _payFine(self) -> None:
        amount: float = self._askAmount("Amount to pay:")
        self._controller.payFine(amount)
        message: str = self._controller.lastMessage or f"Paid ${amount:.2f}."
        self.showMessage(message)

    def _addBook(self) -> None:
        isbn: str = self._ask("ISBN:")
        title: str = self._ask("Title:")
        authorsText: str = self._ask("Authors (separate with commas):")
        authors: List[str] = [author.strip() for author in authorsText.split(",")
                              if author.strip()]
        year: int = self._askNumber("Year:")
        shelfID: str = self._ask("Shelf ID:")
        self._showOutcome(self._controller.addBook(isbn, title, authors,
                                                   year, shelfID))

    def _removeBook(self) -> None:
        isbn: str = self._ask("ISBN:")
        copyNumber: int = self._askNumber("Copy number:")
        self._showOutcome(self._controller.removeBook(isbn, copyNumber))

    def _moveBook(self) -> None:
        isbn: str = self._ask("ISBN:")
        copyNumber: int = self._askNumber("Copy number:")
        newShelfID: str = self._ask("New shelf ID:")
        self._showOutcome(self._controller.moveBook(isbn, copyNumber,
                                                    newShelfID))

    def _addPatron(self) -> None:
        loginID: str = self._ask("New patron's login ID:")
        name: str = self._ask("Name:")
        self._showOutcome(self._controller.addPatron(loginID, name))

    def _updatePatron(self) -> None:
        loginID: str = self._ask("Patron's login ID:")
        name: str = self._ask("New name:")
        self._showOutcome(self._controller.updatePatron(loginID, name))

    def _deletePatron(self) -> None:
        loginID: str = self._ask("Patron's login ID:")
        self._showOutcome(self._controller.deletePatron(loginID))

    def _nextDay(self) -> None:
        self._controller.nextDay()
        message: str = self._controller.lastMessage or "The date moved forward one day."
        self.showMessage(message)

    def _printReport(self) -> None:
        reportTypes: List[ReportType] = list(self.PATRON_REPORTS)
        if isinstance(self._controller.getCurrentUser(), Librarian):
            reportTypes = self.LIBRARIAN_REPORTS + self.PATRON_REPORTS
        for position, reportType in enumerate(reportTypes, start=1):
            self.showMessage(f"  {position}. {reportType.value}")
        choice: int = self._askNumber("Which report?")
        if choice < 1 or choice > len(reportTypes):
            self.showMessage("That is not a report option.")
            return
        chosenReport: ReportType = reportTypes[choice - 1]
        criteria: str = ""
        if chosenReport in (ReportType.BORROWED_IN_PERIOD,
                            ReportType.RETURNED_IN_PERIOD):
            criteria = self._ask("Period, e.g. 2026-11-01 to 2026-11-20:")
        elif chosenReport == ReportType.BOOKS_ON_SHELF:
            criteria = self._ask("Shelf ID:")
        elif chosenReport in (ReportType.BOOKS_ON_HOLD, ReportType.PATRON_INFO):
            criteria = self._ask("Patron's login ID:")
        self.showReport(self._controller.generateReport(chosenReport, criteria))


# ---------------- Small seeded library for the console program ----------------

def buildLibrary() -> Library:
    library: Library = Library()
    library.setCurrentDate(date.today())

    shelfA1: Shelf = Shelf("A1")
    shelfB1: Shelf = Shelf("B1")
    library.getShelves().append(shelfA1)
    library.getShelves().append(shelfB1)

    dune: Book = Book("111", "Dune", ["Frank Herbert"], 1965, 1)
    duneSecondCopy: Book = Book("111", "Dune", ["Frank Herbert"], 1965, 2)
    hobbit: Book = Book("222", "The Hobbit", ["J. R. R. Tolkien"], 1937, 1)
    shelfA1.addBook(dune)
    shelfA1.addBook(duneSecondCopy)
    shelfB1.addBook(hobbit)

    patron: Patron = Patron("john", "John Doe", library.nextPatronNumber())
    patron.setPassword("pw")
    library.addUser(patron)

    librarian: Librarian = Librarian("admin", "Ada Admin")
    librarian.setPassword("pw")
    library.addUser(librarian)

    return library


