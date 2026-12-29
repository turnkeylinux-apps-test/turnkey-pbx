"""Services, modules, phones, certificate"""

import subprocess

menu_label = "Status"
menu_order = -5


def run():
    console.infobox("Checking...")
    result = subprocess.run(["/usr/local/sbin/turnkey-pbx-status"], text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    console.scrollbox("Status", result.stdout)
