#!/usr/bin/python3
"""Set password and email of the administrator of the telephone system

Option:
    --pass=     unless provided, will ask interactively
    --email=    unless provided, will ask interactively
"""

import getopt
import json
import os
import subprocess
import sys

from libinithooks import inithooks_cache
from libinithooks.dialog_wrapper import Dialog


def usage(s=None):
    if s:
        print("Error:", s, file=sys.stderr)
    print(f"Syntax: {sys.argv[0]} [options]", file=sys.stderr)
    print(__doc__, file=sys.stderr)
    sys.exit(1)


def main():
    try:
        opts, _ = getopt.gnu_getopt(sys.argv[1:], "h",
                                    ["help", "pass=", "email="])
    except getopt.GetoptError as e:
        usage(e)

    password = os.environ.pop("APP_PASS", "")
    email = ""
    for opt, val in opts:
        if opt in ("-h", "--help"):
            usage()
        elif opt == "--pass":
            password = val
        elif opt == "--email":
            email = val

    dialog = Dialog("TurnKey Linux - First boot configuration")

    if not password:
        password = dialog.get_password(
            "PBX administrator password",
            "Enter new password for the user 'admin' of the web"
            " administration of the telephone system.", pass_req=8)

    if not email:
        email = dialog.get_email(
            "PBX administrator email",
            "Enter the email address that gets the notices of the telephone"
            " system, such as security updates.",
            inithooks_cache.read("APP_EMAIL") or "admin@example.com")
    inithooks_cache.write("APP_EMAIL", email)

    subprocess.run(
        ["runuser", "-u", "asterisk", "--", "php",
         "/usr/local/lib/turnkey-pbx/pbx.php", "admin"],
        input=json.dumps({"password": password, "email": email}),
        text=True, check=True)


if __name__ == "__main__":
    main()
