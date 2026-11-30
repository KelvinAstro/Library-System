PRAGMA foreign_keys = ON;


CREATE TABLE IF NOT EXISTS library_state (
    id                  INTEGER PRIMARY KEY CHECK (id = 1),
    library_date        TEXT    NOT NULL,          -- YYYY-MM-DD
    last_patron_number  INTEGER NOT NULL DEFAULT 0,
    last_next_day_run   TEXT                       -- real date Next-Day last ran
);

CREATE TABLE IF NOT EXISTS shelves (
    shelf_id  TEXT    PRIMARY KEY,
    capacity  INTEGER NOT NULL DEFAULT 50 CHECK (capacity BETWEEN 1 AND 50)
);

CREATE TABLE IF NOT EXISTS books (
    isbn         TEXT    NOT NULL,
    copy_number  INTEGER NOT NULL CHECK (copy_number >= 1),
    title        TEXT    NOT NULL,
    authors      TEXT    NOT NULL,                 -- "Lee; Smith"
    year         INTEGER NOT NULL,
    shelf_id     TEXT    REFERENCES shelves(shelf_id),
    status       TEXT    NOT NULL DEFAULT 'ON_SHELF'
                 CHECK (status IN ('ON_SHELF', 'ON_LOAN', 'ON_HOLD',
                                   'ON_LOAN_AND_ON_HOLD', 'LOST',
                                   'DAMAGED', 'IN_REPAIR')),
    PRIMARY KEY (isbn, copy_number)
);

CREATE TABLE IF NOT EXISTS users (
    login_id       TEXT    PRIMARY KEY,
    name           TEXT    NOT NULL,
    password_hash  TEXT,
    address        TEXT,
    phone          TEXT,
    email          TEXT,
    role           TEXT    NOT NULL CHECK (role IN ('PATRON', 'LIBRARIAN')),
    patron_number  INTEGER UNIQUE,                 
    fines          REAL    NOT NULL DEFAULT 0 CHECK (fines >= 0),
    CHECK (role = 'LIBRARIAN' OR patron_number IS NOT NULL)
);


CREATE TABLE IF NOT EXISTS loans (
    loan_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    login_id     TEXT    NOT NULL REFERENCES users(login_id) ON DELETE CASCADE,
    isbn         TEXT    NOT NULL,
    copy_number  INTEGER NOT NULL,
    loan_date    TEXT    NOT NULL,
    due_date     TEXT,
    return_date  TEXT,
    renewed      INTEGER NOT NULL DEFAULT 0 CHECK (renewed IN (0, 1)),
    FOREIGN KEY (isbn, copy_number) REFERENCES books(isbn, copy_number)
        ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS holds (
    hold_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    login_id     TEXT    NOT NULL REFERENCES users(login_id) ON DELETE CASCADE,
    isbn         TEXT    NOT NULL,
    copy_number  INTEGER NOT NULL,
    hold_date    TEXT    NOT NULL,
    call_date    TEXT,
    FOREIGN KEY (isbn, copy_number) REFERENCES books(isbn, copy_number)
        ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS fines (
    fine_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    login_id   TEXT    NOT NULL REFERENCES users(login_id) ON DELETE CASCADE,
    amount     REAL    NOT NULL CHECK (amount > 0),
    kind       TEXT    NOT NULL CHECK (kind IN ('CHARGE', 'PAYMENT')),
    fine_date  TEXT    NOT NULL
);


CREATE TRIGGER IF NOT EXISTS shelf_not_full
BEFORE INSERT ON books
WHEN NEW.shelf_id IS NOT NULL
 AND (SELECT COUNT(*) FROM books WHERE shelf_id = NEW.shelf_id)
     >= (SELECT capacity FROM shelves WHERE shelf_id = NEW.shelf_id)
BEGIN
    SELECT RAISE(ABORT, 'Shelf is full');
END;

CREATE TRIGGER IF NOT EXISTS shelf_not_full_on_move
BEFORE UPDATE OF shelf_id ON books
WHEN NEW.shelf_id IS NOT NULL
 AND (SELECT COUNT(*) FROM books WHERE shelf_id = NEW.shelf_id)
     >= (SELECT capacity FROM shelves WHERE shelf_id = NEW.shelf_id)
BEGIN
    SELECT RAISE(ABORT, 'Shelf is full');
END;


CREATE TRIGGER IF NOT EXISTS loan_limit
BEFORE INSERT ON loans
WHEN NEW.return_date IS NULL
 AND (SELECT COUNT(*) FROM loans
      WHERE login_id = NEW.login_id AND return_date IS NULL) >= 2
BEGIN
    SELECT RAISE(ABORT, 'Loan limit of 2 reached');
END;

CREATE TRIGGER IF NOT EXISTS hold_limit
BEFORE INSERT ON holds
WHEN (SELECT COUNT(*) FROM holds WHERE login_id = NEW.login_id) >= 2
BEGIN
    SELECT RAISE(ABORT, 'Hold limit of 2 reached');
END;










