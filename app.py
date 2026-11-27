import os
import sqlite3
from functools import wraps
from pathlib import Path

from flask import Flask, redirect, render_template, request, url_for

from Library_Circulation_System import (Book, Librarian, Library,
                                        LibraryController, Patron,
                                        ReportType, Shelf)
import db

app = Flask(__name__)
DATABASE_PATH: str = os.environ.get("LCS_DB", str(Path(__file__).with_name("lcs.db")))
