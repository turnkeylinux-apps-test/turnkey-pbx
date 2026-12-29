"""Public address, for phones and lines outside the network"""

import subprocess

menu_label = "Public address"
menu_order = -4

COMMAND = "/usr/local/sbin/turnkey-pbx-nat"


def command(*arguments):
    console.infobox("Please wait...")
    result = subprocess.run([COMMAND, *arguments], text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    console.msgbox("Public address", result.stdout.strip() or "Done.",
                   autosize=True)


def run():
    while True:
        now = subprocess.run([COMMAND], text=True,
                             stdout=subprocess.PIPE).stdout
        code, choice = console.menu(
            "Public address",
            "Needed when phones or lines are on the other side of the router."
            f" A change ends the calls in progress.\n\n{now}",
            [("Find", "Find the public address and set it"),
             ("Write", "Write the public address"),
             ("None", "Telephone system for the local network only")])
        if code != "ok":
            return
        if choice == "Find":
            command("auto")
        elif choice == "None":
            command("--off")
        else:
            code, address = console.inputbox("Public address",
                                             "IPv4 address of the router")
            if code == "ok" and address.strip():
                command(address.strip())
