"""Admin password tool.

  python manage.py set-password   save a password for the dashboard on this machine
  python manage.py hash           print a hash to use as ISYE_ADMIN_PASSWORD_HASH on a host
"""
import getpass
import sys

import store


def ask():
    first = getpass.getpass("Admin password (min 10 characters): ")
    if len(first) < 10:
        sys.exit("Password is too short.")
    if first != getpass.getpass("Repeat password: "):
        sys.exit("Passwords do not match.")
    return first


def main():
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "set-password":
        store.set_password(ask())
        print("Saved. You can now log in at /admin/login")
    elif command == "hash":
        print(store.make_hash(ask()))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
