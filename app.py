import os
import sqlite3
from functools import wraps
from pathlib import Path
from typing import Any, Callable
from datetime import date

from flask import Flask, redirect, render_template, request, url_for
from werkzeug.datastructures import ImmutableMultiDict
from werkzeug.wrappers import Response

from Library_Circulation_System import (Book, Librarian, Library,
                                        LibraryController, Patron,
                                        LoanRecord, ReportType, Shelf, User)
import db

app = Flask(__name__)
DATABASE_PATH: str = os.environ.get("LCS_DB", str(Path(__file__).with_name("lcs.db")))

Message = dict[str, str]

Page = str | Response

Row = dict[str, Any]


def build_library() -> Library:
    library = Library()


    library.getShelves().append(Shelf("A1"))
    library.getShelves().append(Shelf("B1"))

    library.getShelves()[0].addBook(Book("978-0441172719", "Dune", ["Herbert"], 1965, library))

    patron = Patron("Test", "Test Patron", library.nextPatronNumber())
    patron.setPassword("pw")
    library.addUser(patron)

    librarian = Librarian("admin", "Kelvin Kariuki")
    librarian.setPassword("password")
    library.addUser(librarian)

    return library

def open_library(path: str | Path) -> Library:
    db.init_db(path)
    if db.is_empty(path):
        db.save_library(build_library(), path)
    return db.load_library(path)

library: Library = open_library(DATABASE_PATH)
controller = LibraryController(library)

def persist(library: Library, controller: LibraryController) -> str | None:
    try:
        db.save_library(library, DATABASE_PATH)
        return None
    except sqlite3.Error as error:
        user = controller._currentUser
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

    text: str = controller.lastMessage
    database_error: str = persist()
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
 
 
def to_float(value: str | None, field: str) -> float:
    try:
        return float((value or "").strip())
    except ValueError:
        raise ValueError(f"{field} must be a number.")

def bad_input(error: ValueError) -> Message:
    return {"kind": "err", "text": str(error)}

def my_loans() -> tuple[list[Row] | None, str | None]:
    user: User | None = current_user()

    if not isinstance(user, Patron):
        return [], None
    try:
        rows: list[Row] = []
        loan: LoanRecord
        for loan in user.activeLoans():
            book = loan.getBook()
            rows.append({"title": book.getTitle(), "isbn": book.getISBN(),
                                     "copy": book.getCopyNumber(), "due": loan.getDueDate(),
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
    @wraps(view)
    def wrapper(*arguments: Any, **keyword_arguments: Any) -> Page:
        user: User | None = current_user()
        if user is None:
            return redirect(url_for("login"))
        if not is_librarian(user):
            return redirect(url_for("menu"))
        return view(*arguments, **keyword_arguments)
    return wrapper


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


@app.route("/logout")
def logout() -> Page:
    message: Message | None
    _result, message = call(controller.logout)
    return render_template("logout.html", msg=message)


@app.route("/menu")
@login_required
def menu() -> Page:
    return render_template("menu.html")

@app.route("/borrow", methods=["GET", "POST"])
@login_required
def borrow() -> Page:
    message: Message | None = None
    if request.method == "POST":
        try:
            copy_number: int = to_integer(request.form.get("copyNumber"), "Copy number")
            _result, message = call(controller.borrowBook,
                          request.form.get("isbn", "").strip(), copy_number)
        except ValueError as error:
            message = bad_input(error)
    return render_template("borrow.html", msg=message)

@app.route("/borrow", methods=["GET", "POST"])
@login_required
def borrow() -> Page:
    message: Message | None = None
    if request.method == "POST":
        try:
            copy_number: int = to_integer(request.form.get("copyNumber"), "Copy number")
            _result, message = call(controller.borrowBook,
                          request.form.get("isbn", "").strip(), copy_number)
        except ValueError as error:
            message = bad_input(error)
    return render_template("borrow.html", msg=message)


@app.route("/return", methods=["GET", "POST"])
@login_required
def return_book() -> Page:
    message: Message | None = None
    if request.method == "POST":
        try:
            copy_number: int = to_integer(request.form.get("copyNumber"), "Copy number")
            _result, message = call(controller.returnBook,
                          request.form.get("isbn", "").strip(), copy_number)
        except ValueError as error:
            message = bad_input(error)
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
        _result, message = call(controller.placeHold,
                      request.form.get("isbn", "").strip())
    return render_template("hold.html", msg=message)


@app.route("/renew", methods=["GET", "POST"])
@login_required
def renew() -> Page:
    message: Message | None = None
    if request.method == "POST":
        try:
            copy_number: int = to_integer(request.form.get("copyNumber"), "Copy number")
            _result, message = call(controller.renewBook,
                          request.form.get("isbn", "").strip(), copy_number)
        except ValueError as error:
            message = bad_input(error)
    loans: list[Row] | None
    loans_error: str | None
    loans, loans_error = my_loans()
    return render_template("renew.html", msg=message, loans=loans,
                           loans_error=loans_error)


@app.route("/search", methods=["GET", "POST"])
@login_required
def search() -> Page:
    message: Message | None = None
    books: list[Row] | None = None
    form: ImmutableMultiDict[str, str] = request.form
    if request.method == "POST":
        title: str = form.get("title", "").strip()
        author: str = form.get("author", "").strip()
        try:
            fromYear: int = to_integer(form.get("fromYear"), "From year", default=0)
            toYear: int = to_integer(form.get("toYear"), "To year", default=0)
            if not title and not author:
                message = {"kind": "err", "text": "Please enter a title or an author."}
            elif fromYear and toYear and fromYear > toYear:
                message = {"kind": "err", "text": "The From year must be earlier "
                       "than or equal to the To year."}
            else:
                result: list[Book] | None
                result, message = call(controller.searchBooks,
                                   title, author, fromYear, toYear)
                if result is not None:
                    books = []
                    book: Book
                    for book in result:
                        books.append({"title": book.getTitle(),
                                      "authors": ", ".join(book.getAuthors()),
                                      "year": book.getYear(), "isbn": book.getISBN(),
                                      "copy": book.getCopyNumber(),
                                      "status": book.getStatus().value})
                    message = message or {"kind": "info", "text":
                                  f"{len(books)} book(s) found." if books else
                                  "No books match your search."}
        except ValueError as error:
            message = bad_input(error)
        except Exception as error:
            message = {"kind": "err", "text": f"{type(error).__name__}: {error}"}
    return render_template("search.html", msg=message, books=books, form=form)

@app.route("/pay", methods=["GET", "POST"])
@login_required
def pay() -> Page:
    message: Message | None = None
    if request.method == "POST":
        try:
            amount: float = to_float(request.form.get("amount"), "Payment amount")
            if amount <= 0:
                message = {"kind": "err",
                       "text": "Please enter an amount greater than $0.00."}
            else:
                _result, message = call(controller.payFine, amount)
                message = message or {"kind": "ok",
                              "text": f"Payment of ${amount:.2f} received."}
        except ValueError as error:
            message = bad_input(error)
    user: User | None = current_user()
    fines: float | None = user.getFines() if isinstance(user, Patron) else None
    return render_template("pay.html", msg=message, fines=fines)


PATRON_REPORTS: list[ReportType] = [ReportType.MY_BORROWED_BOOKS,
                                    ReportType.MY_HOLDS, ReportType.MY_ACCOUNT]
LIBRARIAN_REPORTS: list[ReportType] = [ReportType.BORROWED_IN_PERIOD,
                                       ReportType.RETURNED_IN_PERIOD,
                                       ReportType.BOOKS_ON_SHELF,
                                       ReportType.BOOKS_ON_HOLD,
                                       ReportType.PATRON_INFO]


@app.route("/report", methods=["GET", "POST"])
@login_required
def report() -> Page:
    message: Message | None = None
    text: str | None = None
    types: list[ReportType] = (LIBRARIAN_REPORTS if is_librarian(current_user())
                               else PATRON_REPORTS)
    if request.method == "POST":
        reportType: ReportType | None
        try:
            reportType = ReportType[request.form.get("reportType", "")]
        except KeyError:
            reportType = None
        if reportType is None or reportType not in types:
            message = {"kind": "err", "text": "Please choose a report."}
        else:
            text, message = call(controller.generateReport, reportType,
                             request.form.get("criteria", "").strip())
            if text is not None and not message:
                message = {"kind": "info",
                       "text": f"{reportType.value} (generated {library.getCurrentDate()})"}
    return render_template("report.html", msg=message, report=text, types=types)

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
        try:
            copy_number: int = to_integer(request.form.get("copyNumber"), "Copy number")
            _result, message = call(controller.removeBook,
                          request.form.get("isbn", "").strip(), copy_number)
        except ValueError as error:
            message = bad_input(error)
    return render_template("remove_book.html", msg=message)


@app.route("/move-book", methods=["GET", "POST"])
@librarian_required
def move_book() -> Page:
    message: Message | None = None
    if request.method == "POST":
        try:
            copy_number: int = to_integer(request.form.get("copyNumber"), "Copy number")
            _result, message = call(controller.moveBook,
                          request.form.get("isbn", "").strip(), copy_number,
                          request.form.get("shelfID", "").strip())
        except ValueError as error:
            message = bad_input(error)
    return render_template("move_book.html", msg=message)


@app.route("/patrons", methods=["GET", "POST"])
@librarian_required
def patrons() -> Page:
    """Add or Delete a Patron. (Update is left out for now.)"""
    message: Message | None = None
    form: ImmutableMultiDict[str, str] = request.form
    if request.method == "POST":
        action: str | None = form.get("action")
        loginID: str = form.get("loginID", "").strip()
        name: str = form.get("name", "").strip()
        if not loginID:
            message = {"kind": "err", "text": "Please enter a loginID."}
        elif action == "add":
            if not name:
                message = {"kind": "err", "text": "Please enter the patron name."}
            else:
                _result, message = call(controller.addPatron, loginID, name)
        elif action == "delete":
            _result, message = call(controller.deletePatron, loginID)
        else:
            message = {"kind": "err", "text": "Please choose Add or Delete."}
    return render_template("patrons.html", msg=message)


@app.route("/next-day", methods=["GET", "POST"])
@librarian_required
def next_day() -> Page:
    message: Message | None = None
    step: str = "start"
    if request.method == "POST":
        if request.form.get("confirm") == "yes":
            _result, message = call(controller.nextDay)
            message = message or {"kind": "ok",
                          "text": f"The library date is now {library.getCurrentDate()}."}
            step = "done"
        else:
            step = "confirm"
    return render_template("next_day.html", msg=message, step=step)


if __name__ == "__main__":
    app.run(debug=True)