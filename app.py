import os
import sqlite3
from datetime import date
from functools import wraps
from pathlib import Path
from typing import Any, Callable

from flask import Flask, redirect, render_template, request, url_for
from werkzeug.datastructures import ImmutableMultiDict
from werkzeug.wrappers import Response

from Library_Circulation_System import (Book, BookStatus, Librarian, Library,
                                        LibraryController, Patron,
                                        LoanRecord, ReportType, Shelf, User)
import db

app = Flask(__name__)
DATABASE_PATH: str = os.environ.get("LCS_DB", str(Path(__file__).with_name("lcs.db")))

Message = dict[str, str]

Page = str | Response

Row = dict[str, Any]


def build_library() -> Library:
    """Test data for the first run. The names match the Submission 3 test cases."""
    library: Library = Library()

    shelfA1: Shelf = Shelf("A1")
    shelfB1: Shelf = Shelf("B1")
    library.getShelves().append(shelfA1)
    library.getShelves().append(shelfB1)

    shelfA1.addBook(Book("978-0441172719", "Dune", ["Frank Herbert"], 1965, 1))
    shelfA1.addBook(Book("978-0441172719", "Dune", ["Frank Herbert"], 1965, 2))
    shelfA1.addBook(Book("978-1260423310", "Software Engineering: A Practitioner's Approach",
                         ["Roger Pressman", "Bruce Maxim"], 2019, 1))
    shelfB1.addBook(Book("978-0262046305", "Introduction to Algorithms",
                         ["Thomas Cormen", "Charles Leiserson"], 2022, 1))
    shelfB1.addBook(Book("978-0307474278", "The Da Vinci Code", ["Dan Brown"], 2009, 1))

    patron: Patron = Patron("Test", "Test Patron", library.nextPatronNumber())
    patron.setPassword("pw")
    patron.setEmail("test.patron@example.com")
    library.addUser(patron)

    minJin: Patron = Patron("Mjin", "Min Jin", library.nextPatronNumber())
    minJin.setPassword("Library#2026")
    minJin.setAddress("12 Main Street")
    minJin.setPhone("555-123-4567")
    minJin.setEmail("min.jin@example.com")
    minJin.addFine(1.80)
    library.addUser(minJin)

    bobSmith: Patron = Patron("Bsmith", "Bob Smith", library.nextPatronNumber())
    bobSmith.setPassword("pw")
    bobSmith.setEmail("bob.smith@example.com")
    bobSmith.addFine(6.50)   # over the $5.00 limit, so borrowing is blocked
    library.addUser(bobSmith)

    librarian: Librarian = Librarian("admin", "Kelvin Kariuki")
    librarian.setPassword("password")
    librarian.setEmail("admin@example.com")
    library.addUser(librarian)

    return library


def open_library(path: str | Path) -> Library:
    db.init_db(path)
    if db.is_empty(path):
        db.save_library(build_library(), path)
    return db.load_library(path)


library: Library = open_library(DATABASE_PATH)
controller: LibraryController = LibraryController(library)


def persist() -> str | None:
    global library, controller
    try:
        db.save_library(library, DATABASE_PATH)
        return None
    except sqlite3.Error as error:
        user: User | None = controller._currentUser
        library = db.load_library(DATABASE_PATH)
        old_message: str | None = controller.lastMessage
        controller = LibraryController(library)
        controller._currentUser = (library.findUser(user.getloginID())
                                   if user else None)
        controller.lastMessage = old_message

        return f"The database refused the change, so it was undone: {error}"


def call(method: Callable[..., Any], *arguments: Any) -> tuple[Any, Message | None]:

    controller.lastMessage = None
    name: str = method.__name__
    result: Any

    try:
        result = method(*arguments)
    except NotImplementedError as error:
        return None, {"kind": "err",
                      "text": f"Not implemented: {error or name + '()'}"}
    except Exception as error:
        return None, {"kind": "err",
                      "text": f"{name}() raised {type(error).__name__}: {error}"}

    text: str | None = controller.lastMessage
    database_error: str | None = persist()
    if database_error:
        return False, {"kind": "err", "text": database_error}
    if result is True:
        return result, {"kind": "ok", "text": text or f"{name}() succeeded."}
    if result is False:
        return result, {"kind": "err", "text": text or f"{name}() failed."}
    return result, {"kind": "info", "text": text} if text else None


def current_user() -> User | None:
    try:
        return controller.getCurrentUser()
    except Exception:
        return None


def is_librarian(user: User | None) -> bool:
    return isinstance(user, Librarian)


def to_integer(value: str | None, field: str, default: int | None = None) -> int:
    """Turn form text into an int, or raise ValueError with a friendly text."""
    value = (value or "").strip()
    if value == "" and default is not None:
        return default
    try:
        return int(value)
    except ValueError:
        raise ValueError(f"{field} must be a whole number.")


def bad_input(error: ValueError) -> Message:
    return {"kind": "err", "text": str(error)}


def form_text(field: str) -> str:
    """One form field exactly as typed (spaces kept), so the controller can
    reject blank or space-only entries with its own message."""
    return request.form.get(field, "")


def optional_text(field: str) -> str | None:
    """A form field that may be left empty: None means 'don't change it'."""
    value: str = request.form.get(field, "")
    return value if value != "" else None


def last_email() -> dict[str, str] | None:
    """The newest simulated email the controller 'sent' (forgot username/password)."""
    if not controller.sentEmails:
        return None
    address: str
    subject: str
    body: str
    address, subject, body = controller.sentEmails[-1]
    return {"to": address, "subject": subject, "body": body}


def book_row(book: Book) -> Row:
    return {"title": book.getTitle(), "authors": ", ".join(book.getAuthors()),
            "year": book.getYear(), "isbn": book.getISBN(),
            "copyNumber": book.getCopyNumber(), "status": book.getStatus().value}


def patron_row(patron: Patron) -> Row:
    return {"loginID": patron.getloginID(), "name": patron.getName(),
            "card": patron.getCardNumber(), "address": patron.getAddress() or "",
            "phone": patron.getPhone() or "", "email": patron.getEmail() or "",
            "fines": patron.getFines()}


def my_loans() -> tuple[list[Row] | None, str | None]:
    user: User | None = current_user()

    if not isinstance(user, Patron):
        return [], None
    try:
        rows: list[Row] = []
        loan: LoanRecord
        for loan in user.activeLoans():
            book: Book = loan.getBook()
            rows.append({"title": book.getTitle(), "isbn": book.getISBN(),
                         "copyNumber": book.getCopyNumber(), "due": loan.getDueDate(),
                         "status": book.getStatus().value})
        return rows, None
    except Exception as error:
        return None, f"Could not list your loans: {type(error).__name__}: {error}"


@app.context_processor
def inject_globals() -> dict[str, Any]:
    user: User | None = current_user()
    today: date | None

    try:
        today = library.getCurrentDate()
    except Exception:
        today = None
    return {"user": user, "librarian": is_librarian(user), "today": today}


def login_required(view: Callable[..., Page]) -> Callable[..., Page]:
    @wraps(view)
    def wrapper(*arguments: Any, **keyword_arguments: Any) -> Page:
        if current_user() is None:
            return redirect(url_for("login"))
        return view(*arguments, **keyword_arguments)
    return wrapper


def librarian_required(view: Callable[..., Page]) -> Callable[..., Page]:
    """Patrons are sent back to the menu, which shows an 'Access denied' warning."""
    @wraps(view)
    def wrapper(*arguments: Any, **keyword_arguments: Any) -> Page:
        user: User | None = current_user()
        if user is None:
            return redirect(url_for("login"))
        if not is_librarian(user):
            return redirect(url_for("menu", denied="yes"))
        return view(*arguments, **keyword_arguments)
    return wrapper


# ---------------------------------------------------------------------------
# Login / Logout / Forgot username / Forgot password / Menu
# ---------------------------------------------------------------------------

@app.route("/")
def index() -> Page:
    return redirect(url_for("menu" if current_user() else "login"))


@app.route("/login", methods=["GET", "POST"])
def login() -> Page:
    message: Message | None = None
    if request.method == "POST":
        loginID: str = request.form.get("loginID", "").strip()
        password: str = request.form.get("password", "")
        if not loginID or not password:
            message = {"kind": "err",
                       "text": "Please enter both your loginID and password."}
        else:
            succeeded: Any
            succeeded, message = call(controller.login, loginID, password)
            if succeeded:
                if current_user() is not None:
                    return redirect(url_for("menu"))
                _result, message = call(controller.getCurrentUser)
                message = message or {"kind": "err", "text":
                                      "login() returned True but did not set the "
                                      "current user, so getCurrentUser() is None."}
    return render_template("login.html", msg=message)


@app.route("/forgot-username", methods=["GET", "POST"])
def forgot_username() -> Page:
    message: Message | None = None
    email: dict[str, str] | None = None
    if request.method == "POST":
        emailsBefore: int = len(controller.sentEmails)
        _result, message = call(controller.recoverUsername, form_text("email"))
        if len(controller.sentEmails) > emailsBefore:
            email = last_email()
    return render_template("forgot_username.html", msg=message, email=email)


@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password() -> Page:
    message: Message | None = None
    email: dict[str, str] | None = None
    if request.method == "POST":
        emailsBefore: int = len(controller.sentEmails)
        _result, message = call(controller.resetPassword,
                                form_text("loginID"), form_text("email"))
        if len(controller.sentEmails) > emailsBefore:
            email = last_email()
    return render_template("forgot_password.html", msg=message, email=email)


@app.route("/logout")
def logout() -> Page:
    message: Message | None
    _result, message = call(controller.logout)
    return render_template("logout.html", msg=message)


@app.route("/menu")
@login_required
def menu() -> Page:
    message: Message | None = None
    if request.args.get("denied"):
        message = {"kind": "err",
                   "text": "Access denied: this is a librarian-only function."}
    return render_template("menu.html", msg=message)


# ---------------------------------------------------------------------------
# Patron pages (a librarian can also borrow and take payments for a patron)
# ---------------------------------------------------------------------------

@app.route("/borrow", methods=["GET", "POST"])
@login_required
def borrow() -> Page:
    message: Message | None = None
    if request.method == "POST":
        if is_librarian(current_user()):
            _result, message = call(controller.borrowForPatron, form_text("patron"),
                                    form_text("isbn"), form_text("copyNumber"))
        else:
            _result, message = call(controller.borrowBook,
                                    form_text("isbn"), form_text("copyNumber"))
    return render_template("borrow.html", msg=message)


@app.route("/return", methods=["GET", "POST"])
@login_required
def return_book() -> Page:
    message: Message | None = None
    if request.method == "POST":
        _result, message = call(controller.returnBook,
                                form_text("isbn"), form_text("copyNumber"))
    loans: list[Row] | None
    loans_error: str | None
    loans, loans_error = my_loans()
    return render_template("return.html", msg=message, loans=loans,
                           loans_error=loans_error)


@app.route("/hold", methods=["GET", "POST"])
@login_required
def hold() -> Page:
    message: Message | None = None
    if request.method == "POST":
        _result, message = call(controller.placeHold, form_text("isbn"))
    return render_template("hold.html", msg=message)


@app.route("/renew", methods=["GET", "POST"])
@login_required
def renew() -> Page:
    message: Message | None = None
    if request.method == "POST":
        _result, message = call(controller.renewBook,
                                form_text("isbn"), form_text("copyNumber"))
    loans: list[Row] | None
    loans_error: str | None
    loans, loans_error = my_loans()
    return render_template("renew.html", msg=message, loans=loans,
                           loans_error=loans_error)


SEARCH_FIELDS: list[tuple[str, str]] = [("title", "Title (T)"), ("author", "Author (A)"),
                                        ("isbn", "ISBN (#)")]
SORT_CHOICES: list[tuple[str, str]] = [("title", "Title A-Z"),
                                       ("author", "Author last name A-Z"),
                                       ("year", "Year, oldest first"),
                                       ("year-desc", "Year, newest first")]


@app.route("/search", methods=["GET", "POST"])
@login_required
def search() -> Page:
    message: Message | None = None
    books: list[Row] | None = None
    form: ImmutableMultiDict[str, str] = request.form
    if request.method == "POST":
        result: list[Book] | None
        result, message = call(controller.searchBooksBy, form.get("field", "title"),
                               form_text("term"), form.get("sortBy", "title"))
        if result:
            books = [book_row(book) for book in result]
    return render_template("search.html", msg=message, books=books, form=form,
                           fields=SEARCH_FIELDS, sorts=SORT_CHOICES)


CATALOG_ORDERS: dict[str, str] = {"title": "Title A-Z", "author": "Author last name A-Z"}


def author_last_name(book: Book) -> str:
    authors: list[str] = book.getAuthors()
    return authors[0].split()[-1].lower() if authors and authors[0].strip() else ""


@app.route("/catalog")
@login_required
def catalog() -> Page:
    """Every copy in the library, ordered by title or by author."""
    orderBy: str = request.args.get("orderBy", "title")
    if orderBy not in CATALOG_ORDERS:
        orderBy = "title"
    books: list[Book] = library.allBooks()
    if orderBy == "author":
        books.sort(key=lambda book: (author_last_name(book), book.getTitle().lower(),
                                     book.getCopyNumber()))
    else:
        books.sort(key=lambda book: (book.getTitle().lower(), book.getCopyNumber()))
    rows: list[Row] = []
    book: Book
    for book in books:
        shelf: Shelf | None = book.getShelf()
        rows.append(dict(book_row(book), shelf=shelf.getShelfID() if shelf else ""))
    return render_template("catalog.html", books=rows, orderBy=orderBy,
                           orders=CATALOG_ORDERS)


PATRON_ORDERS: dict[str, str] = {"lastName": "Last name A-Z", "loginID": "Login ID A-Z",
                                 "card": "Library card number"}


@app.route("/patron-list")
@librarian_required
def patron_list() -> Page:
    """Every patron with contact details and fines (librarians only)."""
    orderBy: str = request.args.get("orderBy", "lastName")
    if orderBy not in PATRON_ORDERS:
        orderBy = "lastName"
    patronsInOrder: list[Patron] = library.allPatrons()
    if orderBy == "loginID":
        patronsInOrder.sort(key=lambda patron: patron.getloginID().lower())
    elif orderBy == "card":
        patronsInOrder.sort(key=lambda patron: patron.getPatronNumber())
    else:
        patronsInOrder.sort(key=lambda patron: (patron.getLastName().lower(),
                                                patron.getFirstName().lower()))
    rows: list[Row] = []
    patron: Patron
    for patron in patronsInOrder:
        row: Row = patron_row(patron)
        row["loans"] = len(patron.activeLoans())
        row["holds"] = len(patron.getHolds())
        rows.append(row)
    return render_template("patron_list.html", patrons=rows, orderBy=orderBy,
                           orders=PATRON_ORDERS)


@app.route("/pay", methods=["GET", "POST"])
@login_required
def pay() -> Page:
    """The amount goes to the controller exactly as typed, so the controller
    rejects letters, blanks and wrong amounts with its own messages."""
    message: Message | None = None
    user: User | None = current_user()
    patronText: str = form_text("patron")
    if request.method == "POST":
        confirmDonation: bool = request.form.get("confirmDonation") == "yes"
        patronForPayment: str | None = patronText if is_librarian(user) else None
        remainingFines: float | None
        remainingFines, message = call(controller.payFine, form_text("amount"),
                                       patronForPayment, confirmDonation)
        # payFine returns the new balance, or None when the payment was refused.
        if message is not None:
            message["kind"] = "ok" if remainingFines is not None else "err"
    fines: float | None = None
    if isinstance(user, Patron):
        fines = user.getFines()
    elif is_librarian(user) and patronText.strip():
        savedMessage: str | None = controller.lastMessage
        patron: Patron | None = controller.findPatron(patronText)
        controller.lastMessage = savedMessage
        fines = patron.getFines() if patron else None
    return render_template("pay.html", msg=message, fines=fines)


PATRON_REPORTS: list[ReportType] = [ReportType.MY_BORROWED_BOOKS,
                                    ReportType.MY_HOLDS, ReportType.MY_ACCOUNT]
LIBRARIAN_REPORTS: list[ReportType] = [ReportType.BORROWED_IN_PERIOD,
                                       ReportType.RETURNED_IN_PERIOD,
                                       ReportType.BOOKS_ON_SHELF,
                                       ReportType.BOOKS_ON_HOLD,
                                       ReportType.PATRON_INFO]
# The daily reports are the period reports for the current library date only.
DAILY_REPORTS: dict[str, tuple[str, ReportType]] = {
    "DAILY_BORROW": ("Daily Borrow Report", ReportType.BORROWED_IN_PERIOD),
    "DAILY_RETURN": ("Daily Return Report", ReportType.RETURNED_IN_PERIOD),
}


@app.route("/report", methods=["GET", "POST"])
@login_required
def report() -> Page:
    message: Message | None = None
    text: str | None = None
    librarianUser: bool = is_librarian(current_user())
    types: list[ReportType] = LIBRARIAN_REPORTS if librarianUser else PATRON_REPORTS
    daily: dict[str, tuple[str, ReportType]] = DAILY_REPORTS if librarianUser else {}
    if request.method == "POST":
        choice: str = request.form.get("reportType", "")
        criteria: str = request.form.get("criteria", "").strip()
        reportType: ReportType | None
        if choice in daily:
            reportType = daily[choice][1]
            today: date = library.getCurrentDate()
            criteria = f"{today} to {today}"
        else:
            try:
                reportType = ReportType[choice]
            except KeyError:
                reportType = None
        if reportType is None or reportType not in types:
            message = {"kind": "err", "text": "Please choose a report."}
        else:
            text, message = call(controller.generateReport, reportType, criteria)
            if text is not None and not message:
                message = {"kind": "info",
                           "text": f"{reportType.value} (generated {library.getCurrentDate()})"}
    return render_template("report.html", msg=message, report=text, types=types,
                           daily=daily)


# ---------------------------------------------------------------------------
# Librarian pages
# ---------------------------------------------------------------------------

@app.route("/add-book", methods=["GET", "POST"])
@librarian_required
def add_book() -> Page:
    message: Message | None = None
    form: ImmutableMultiDict[str, str] = request.form
    if request.method == "POST":
        isbn: str = form.get("isbn", "").strip()
        title: str = form.get("title", "").strip()
        authors: list[str] = [author.strip() for author in form.get("authors", "").split(",")
                              if author.strip()]
        shelfID: str = form.get("shelfID", "").strip()
        if not (isbn and title and authors and form.get("year", "").strip() and shelfID):
            message = {"kind": "err", "text": "Please fill in ISBN, title, "
                       "author(s), year, and shelf ID."}
        else:
            try:
                year: int = to_integer(form.get("year"), "Year")
                _result, message = call(controller.addBook, isbn, title, authors, year,
                                        shelfID)
            except ValueError as error:
                message = bad_input(error)
    return render_template("add_book.html", msg=message)


@app.route("/remove-book", methods=["GET", "POST"])
@librarian_required
def remove_book() -> Page:
    message: Message | None = None
    if request.method == "POST":
        _result, message = call(controller.removeBook,
                                form_text("isbn"), form_text("copyNumber"))
    return render_template("remove_book.html", msg=message)


@app.route("/move-book", methods=["GET", "POST"])
@librarian_required
def move_book() -> Page:
    message: Message | None = None
    if request.method == "POST":
        _result, message = call(controller.moveBook,
                                form_text("isbn"), form_text("copyNumber"),
                                request.form.get("shelfID", "").strip())
    return render_template("move_book.html", msg=message)


EDITABLE_STATUSES: list[BookStatus] = [BookStatus.ON_SHELF, BookStatus.LOST,
                                       BookStatus.DAMAGED, BookStatus.IN_REPAIR]


@app.route("/book-status", methods=["GET", "POST"])
@librarian_required
def book_status() -> Page:
    message: Message | None = None
    if request.method == "POST":
        status: BookStatus | None
        try:
            status = BookStatus[request.form.get("status", "")]
        except KeyError:
            status = None
        if status is None:
            message = {"kind": "err", "text": "Please choose a status."}
        else:
            _result, message = call(controller.updateBookStatus,
                                    form_text("isbn"), form_text("copyNumber"), status)
    return render_template("book_status.html", msg=message, statuses=EDITABLE_STATUSES)


@app.route("/patrons", methods=["GET", "POST"])
@librarian_required
def patrons() -> Page:
    """Patron Management: search by last name, add, update and delete."""
    message: Message | None = None
    found: list[Row] | None = None
    form: ImmutableMultiDict[str, str] = request.form
    if request.method == "POST":
        action: str | None = form.get("action")
        loginID: str = form_text("loginID")
        if action == "search":
            result: list[Patron] | None
            result, message = call(controller.searchPatrons, form_text("lastName"))
            if result:
                found = [patron_row(patron) for patron in result]
        elif action == "add":
            _result, message = call(controller.addPatron, loginID, form_text("name"),
                                    optional_text("password"), optional_text("address"),
                                    optional_text("phone"), optional_text("email"))
        elif action == "update":
            _result, message = call(controller.updatePatron, loginID,
                                    optional_text("name"), optional_text("address"),
                                    optional_text("phone"), optional_text("email"))
        elif action == "delete":
            _result, message = call(controller.deletePatron, loginID)
        else:
            message = {"kind": "err", "text": "Please choose an action."}
    return render_template("patrons.html", msg=message, found=found)


@app.route("/next-day", methods=["GET", "POST"])
@login_required
def next_day() -> Page:
    """Open to any logged-in user on purpose: when a patron presses the button,
    the controller answers 'Access denied' (test case 'non-librarian')."""
    message: Message | None = None
    step: str = "start"
    if request.method == "POST":
        if request.form.get("confirm") == "yes":
            _result, message = call(controller.nextDay)
            step = "done"
        else:
            step = "confirm"
    return render_template("next_day.html", msg=message, step=step)


if __name__ == "__main__":
    app.run(debug=True)
