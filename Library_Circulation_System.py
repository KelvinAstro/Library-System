from __future__ import annotations

from abc import ABC
from datetime import date
from enum import Enum
from typing import List


class BookStatus(Enum):
    ON_SHELF = "ON_SHELF"
    ON_LOAN = "ON_LOAN"
    ON_HOLD = "ON_HOLD"
    ON_LOAN_AND_ON_HOLD = "ON_LOAN_AND_ON_HOLD"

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
        self._password = password

    def isLocked(self) -> bool:
        return self._locked

    def getFailedLogins(self) -> int:
        return self._failedLogins

    def verifyLogin(self, loginID: str, password: str) -> bool:
        if self._locked or loginID != self.loginID:
            return False
        if self._password is not None and password == self._password:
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
        self._password = newPassword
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

    def getPatronAccount(self) -> Patron | None:
        raise NotImplementedError("getPatronAccount method is not implemented yet.")

    def setPatronAccount(self, patron: Patron) -> None:
        raise NotImplementedError("setPatronAccount method is not implemented yet.")

    def isPatron(self) -> bool:
        raise NotImplementedError("isPatron method is not implemented yet.")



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

    def getShelf(self) -> str | None:
        return self._shelf

    def setShelf(self, shelf: str) -> bool:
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
        self._shelfID = shelfID
        self._books: List[Book] = []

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
    FINE_PER_DAY = 1.00

    def __init__(self, patron: Patron, book: Book, loanDate: date):

        self._patron: Patron = patron
        self._book: Book = book
        self._loanDate: date = loanDate
        self._dueDate: date | None = None
        self._returnDate: date | None = None
        self._renewed: bool = False

    def getPatron(self) -> Patron:
        raise NotImplementedError("getPatron method is not implemented yet.")

    def getBook(self) -> Book:
        raise NotImplementedError("getBook method is not implemented yet.")

    def getLoanDate(self) -> date:
        raise NotImplementedError("getLoanDate method is not implemented yet.")

    def getDueDate(self) -> date | None:
        return self._dueDate

    def getReturnDate(self) -> date | None:
        raise NotImplementedError("getReturnDate method is not implemented yet.")   

    def isRenewed(self) -> bool:
        raise NotImplementedError("isRenewed method is not implemented yet.")

    def isActive(self) -> bool:
        return self._returnDate is None

    def isOverdue(self) -> bool:
        raise NotImplementedError("isOverdue method is not implemented yet.")

    def calculateFine(self) -> float:
        raise NotImplementedError("calculateFine method is not implemented yet.")

    def renew(self) -> bool:
        raise NotImplementedError("renew method is not implemented yet.")

    def close(self, today: date) -> None:
        raise NotImplementedError("close method is not implemented yet.")


class HoldRecord:

    HOLD_DAYS: int = 3

    def __init__(self, patron: Patron, book: Book, holdDate: date):
        self._patron: Patron = patron
        self._book: Book = book
        self._holdDate: date = holdDate
        self._callDate: date | None = None

    def getPatron(self) -> Patron:
        return self._patron

    def getBook(self) -> Book:
        raise NotImplementedError("getBook method is not implemented yet.")

    def getHoldDate(self) -> date:
        raise NotImplementedError("getHoldDate method is not implemented yet.")

    def getCallDate(self) -> date | None:
        raise NotImplementedError("getCallDate method is not implemented yet.")

    def recordCall(self, callDate: date) -> None:
        raise NotImplementedError("recordCall method is not implemented yet.")

    def isExpired(self, today: date) -> bool:
        raise NotImplementedError("isExpired method is not implemented yet.")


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
    def __init__(self, library: Library):
        self._library = library

    def generate(self, reportType: ReportType, criteria: str, user: User) -> str:
        raise NotImplementedError("generateReport method is not implemented yet.")

    def _booksBorrowed(self, fromDate: date, toDate: date) -> str:
        raise NotImplementedError("_booksBorrowed method is not implemented yet.")

    def _booksReturned(self, fromDate: date, toDate: date) -> str:
        raise NotImplementedError("_booksReturned method is not implemented yet.")

    def _booksOnShelf(self, shelfID: str) -> str:
        raise NotImplementedError("_booksOnShelf method is not implemented yet.")

    def _booksOnHold(self, loginID: str) -> str:
        raise NotImplementedError("_booksOnHold method is not implemented yet.")
    
    def _myBorrowedBooks(self, patron: Patron) -> str:
        raise NotImplementedError("_myBorrowedBooks method is not implemented yet.")

    def _myHolds(self, patron: Patron) -> str:
        raise NotImplementedError("_myHolds method is not implemented yet.")

    def _myAccount(self, patron: Patron) -> str:
        raise NotImplementedError("_myAccount method is not implemented yet.")


class LibraryController:
    def __init__(self, library: Library):
        self._library = library
        self._reportGenerator = ReportGenerator(library)

        self._currentUser: User | None = None
        self.lastMessage: str | None = None

    def login(self, loginID: str, password: str) -> bool:
        raise NotImplementedError("login method is not implemented yet.")

    def logout(self) -> None:
        raise NotImplementedError("logout method is not implemented yet.")

    def getCurrentUser(self) -> User | None:
        raise NotImplementedError("getCurrentUser method is not implemented yet.")

    def borrowBook(self, isbn: str, copyNumber: int) -> bool:
        raise NotImplementedError("borrowBook method is not implemented yet.")

    def returnBook(self, isbn: str, copyNumber: int) -> bool:
        raise NotImplementedError("returnBook method is not implemented yet.")

    def placeHold(self, isbn: str) -> bool:
        raise NotImplementedError("placeHold method is not implemented yet.")

    def renewBook(self, isbn: str, copyNumber: int) -> bool:
        raise NotImplementedError("renewBook method is not implemented yet.")

    def searchBooks(self, title: str, author: str, fromYear: int, toYear: int) -> List[Book]:
        raise NotImplementedError("searchBooks method is not implemented yet.")

    def payFine(self, amount: float) -> None:
        raise NotImplementedError("payFine method is not implemented yet.")




    def nextDay(self) -> None:
        raise NotImplementedError("nextDay method is not implemented yet.")

    def addBook(self, isbn: str, title: str, authors: List[str], year: int, shelfID: str) -> bool:
        raise NotImplementedError("addBook method is not implemented yet.")

    def removeBook(self, isbn: str, copyNumber: int) -> bool:
        raise NotImplementedError("removeBook method is not implemented yet.")

    def moveBook(self, isbn: str, copyNumber: int, newShelfID: str) -> bool:
        raise NotImplementedError("moveBook method is not implemented yet.")

    def addPatron(self, loginID: str, name: str) -> bool:
        raise NotImplementedError("addPatron method is not implemented yet.")

    def updatePatron(self, loginID: str, name: str) -> bool:
        raise NotImplementedError("updatePatron method is not implemented yet.")

    def deletePatron(self, loginID: str) -> bool:
        raise NotImplementedError("deletePatron method is not implemented yet.")

    def generateReport(self, reportType: ReportType, criteria: str) -> str:
        raise NotImplementedError("generateReport method is not implemented yet.")

    def _isLibrarian(self) -> bool:
        raise NotImplementedError("_isLibrarian method is not implemented yet.")

    def _currentPatron(self) -> Patron | None:
        return self._currentUser if isinstance(self._currentUser, Patron) else None
        
class LibrarySystem:
    def __init__(self, controller: LibraryController):
        self._controller: LibraryController = controller

    def start(self) -> None:
        raise NotImplementedError("start method is not implemented yet.")

    def showMenu(self) -> None:
        raise NotImplementedError("showMenu method is not implemented yet.")

    def readInput(self) -> str:
        raise NotImplementedError("readInput method is not implemented yet.")

    def showMessage(self, message: str) -> None:
        raise NotImplementedError("showMessage method is not implemented yet.")

    def showResults(self, results: str) -> None:
        raise NotImplementedError("showResults method is not implemented yet.")

    def showReport(self, report: str) -> None:
        raise NotImplementedError("showReport method is not implemented yet.")