"""Update modules and telephone engine, with a way back"""

import subprocess

menu_label = "Updates"
menu_order = -3

COMMAND = "/usr/local/sbin/turnkey-pbx-update"


def command(option):
    console.infobox("Please wait...")
    result = subprocess.run([COMMAND, option], text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    console.scrollbox("Updates", "\n".join(result.stdout.splitlines()[-200:]))


def run():
    while True:
        code, choice = console.menu(
            "Updates",
            "Security updates of the modules are automatic. Before an update"
            " the present state is saved; an update ends the calls in"
            " progress.\n",
            [("Check", "Show what can be updated"),
             ("Modules", "Update the FreePBX modules"),
             ("Engine", "Compile a new Asterisk 22 (up to half an hour)"),
             ("Back", "Go back to the state before the last update")])
        if code != "ok":
            return
        if choice == "Back" and console.yesno(
                "Go back? Changes made after the last update are lost.",
                autosize=True) != "ok":
            continue
        command({"Check": "--check", "Modules": "--modules",
                 "Engine": "--engine", "Back": "--rollback"}[choice])
