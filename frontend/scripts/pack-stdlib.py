"""从 Pyodide 自带的标准库中挑出本项目可能用到的源码，输出为 JSON 清单（由 build-web.mjs 调用）。"""
import json
import re
import sys
import zipfile

DROP_DIRS = ("email|xml|unittest|_pyrepl|http|xmlrpc|wsgiref|html|ctypes|multiprocessing|curses|dbm|ensurepip|venv|tomllib|zoneinfo|pydoc_data"
             "|idlelib|lib2to3|test|tkinter|turtledemo")
DROP_FILES = ("pdb|bdb|tarfile|pydoc|doctest|argparse|_pyio|pickletools|difflib|mailbox|imaplib|statistics|optparse|configparser|smtplib"
              "|poplib|ftplib|plistlib|cProfile|profile|pstats|turtle|trace|timeit|webbrowser|mimetypes|netrc|sched|shelve|wave|gettext|cmd|code"
              "|rlcompleter|zipapp|filecmp|fileinput|getpass|graphlib|nturl2path|pyclbr|quopri|tabnanny|this|antigravity|symtable|ssl|socketserver")
ENCODINGS = "__init__|aliases|utf_8|ascii|latin_1|cp437|raw_unicode_escape|unicode_escape"
drop = re.compile(rf"(?:{DROP_DIRS})/|(?:{DROP_FILES})\.py$|encodings/(?!(?:{ENCODINGS})\.py$)")

z = zipfile.ZipFile(sys.argv[1])
files = [[n, z.read(n).decode()] for n in sorted(z.namelist()) if n.endswith(".py") and not drop.match(n)]
sys.stdout.reconfigure(encoding="utf-8")
json.dump(files, sys.stdout, ensure_ascii=False)
