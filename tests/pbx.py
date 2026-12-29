#!/usr/bin/python3
"""Telephone calls and web pages of the PBX appliance

Makes three extensions, a ring group, a queue and a menu, and removes them at the
end. The phones are inside this script: SIP over UDP, sound in G.711.
"""

import hashlib
import http.cookiejar
import json
import math
import os
import queue
import random
import re
import secrets
import socket
import ssl
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

PASSWORD = os.environ["TKL_TEST_APP_PASS"]
HERE = os.path.dirname(os.path.realpath(__file__))
BASE = random.randrange(4100, 4290, 10)      # no feature code begins so
ONE, TWO, THREE = (str(BASE + i) for i in range(3))
DATA = {
    "extensions": {n: secrets.token_hex(16) for n in (ONE, TWO, THREE)},
    "recorded": TWO, "group": str(BASE + 5), "queue": str(BASE + 6),
    "menu": str(BASE + 7), "user": f"test{BASE}",
    "password": secrets.token_hex(12),
}
TLS = ssl._create_unverified_context()


def fail(text):
    sys.exit(f"pbx: {text}")


def step(text):
    print(f"pbx: {text}", flush=True)


def run(*command, **options):
    result = subprocess.run(command, text=True, capture_output=True, **options)
    if result.returncode:
        fail(f"{' '.join(command)}: {(result.stdout + result.stderr)[-1500:]}")
    return result.stdout.strip()


def engine(command):
    return run("runuser", "-u", "asterisk", "--", "asterisk", "-rx", command)


def wait(function, seconds, text):
    end = time.time() + seconds
    while time.time() < end:
        result = function()
        if result:
            return result
        time.sleep(0.3)
    fail(text)


# --- sound

def ulaw(sample):
    sign = 0x80 if sample < 0 else 0
    sample = min(abs(sample), 32635) + 132
    exponent = sample.bit_length() - 8
    return ~(sign | exponent << 4 | sample >> exponent + 3 & 15) & 255


def linear(byte):
    byte = ~byte & 255
    value = ((byte & 15) << 3) + 132 << (byte >> 4 & 7)
    return 132 - value if byte & 0x80 else value - 132


def tone(frequency):
    """One second"""
    return bytes(ulaw(int(9000 * math.sin(2 * math.pi * frequency * i / 8000)))
                 for i in range(8000))


def strength(data, frequency):
    """Part of the sound that is this tone: 0-1"""
    samples = [linear(b) for b in data]
    power = sum(s * s for s in samples)
    if not power:
        return 0
    real = sum(s * math.cos(2 * math.pi * frequency * i / 8000)
               for i, s in enumerate(samples))
    imag = sum(s * math.sin(2 * math.pi * frequency * i / 8000)
               for i, s in enumerate(samples))
    return 2 * (real ** 2 + imag ** 2) / (len(samples) * power)


class Call:
    """Sound of a call: sends a tone, keeps what arrives"""

    def __init__(self, frequency):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.settimeout(0.2)
        self.port = self.sock.getsockname()[1]
        self.sound = tone(frequency)
        self.remote = None
        self.heard = bytearray()
        self.digits = queue.Queue()
        self.ended = threading.Event()
        self.answered = threading.Event()
        self.status = None
        threading.Thread(target=self.send, daemon=True).start()
        threading.Thread(target=self.receive, daemon=True).start()

    def sdp(self):
        return (f"v=0\r\no=- {self.port} 1 IN IP4 127.0.0.1\r\ns=-\r\n"
                "c=IN IP4 127.0.0.1\r\nt=0 0\r\n"
                f"m=audio {self.port} RTP/AVP 0 101\r\na=rtpmap:0 PCMU/8000\r\n"
                "a=rtpmap:101 telephone-event/8000\r\na=fmtp:101 0-16\r\n"
                "a=ptime:20\r\na=sendrecv\r\n")

    def connect(self, sdp):
        port = re.search(r"m=audio (\d+)", sdp)
        if port:
            address = re.search(r"c=IN IP4 (\S+)", sdp)[1]
            self.remote = (address, int(port[1]))

    def send(self):
        sequence = stamp = 0
        source = random.getrandbits(32)
        start = time.time()

        def packet(kind, data, when):
            nonlocal sequence
            sequence += 1
            if self.remote:
                self.sock.sendto(struct.pack(
                    "!BBHII", 128, kind, sequence, when, source) + data,
                    self.remote)

        while not self.ended.is_set():
            if not self.digits.empty():
                digit = self.digits.get()
                for i in range(1, 11):
                    packet(101 | (128 if i == 1 else 0),
                           struct.pack("!BBH", digit, 10 | (i > 7) << 7,
                                       min(i, 8) * 160), stamp)
                    time.sleep(0.02)
                stamp += 1600
            place = stamp % 8000
            packet(0, self.sound[place:place + 160], stamp)
            stamp += 160
            time.sleep(max(0, start + stamp / 8000 - time.time()))

    def receive(self):
        while not self.ended.is_set():
            try:
                data = self.sock.recv(2048)
            except TimeoutError:
                continue
            if data[1] & 127 == 0:
                self.heard += data[12:]

    def hears(self, frequency, seconds=8):
        end = time.time() + seconds
        while time.time() < end:
            if len(self.heard) > 4000 and strength(
                    bytes(self.heard[-4000:]), frequency) > 0.7:
                return True
            time.sleep(0.2)
        return False


class Phone:
    def __init__(self, user, secret, frequency):
        self.user, self.secret, self.frequency = user, secret, frequency
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.calls = {}
        self.answers = {}
        self.incoming = queue.Queue()
        self.tag = secrets.token_hex(4)
        threading.Thread(target=self.listen, daemon=True).start()

    def put(self, text):
        self.sock.sendto(text.encode(), ("127.0.0.1", 5060))

    def listen(self):
        while True:
            text = self.sock.recv(65535).decode(errors="replace")
            head, _, body = text.partition("\r\n\r\n")
            first, *lines = head.split("\r\n")
            headers = {}
            for line in lines:
                name, _, value = line.partition(":")
                headers.setdefault(name.strip().lower(), []).append(value.strip())
            number, method = headers["cseq"][0].split()
            call = headers["call-id"][0]
            if first.startswith("SIP/2.0"):
                box = self.answers.get((call, int(number)))
                if box:
                    box.put((int(first.split()[1]), headers, body))
                continue
            if method == "ACK":
                continue
            reply = ["SIP/2.0 200 OK", *("Via: " + v for v in headers["via"]),
                     *("Record-Route: " + v for v in headers.get("record-route", [])),
                     f"From: {headers['from'][0]}",
                     f"To: {headers['to'][0]}" + (
                         "" if ";tag=" in headers["to"][0] else f";tag={self.tag}"),
                     f"Call-ID: {call}", f"CSeq: {headers['cseq'][0]}",
                     f"Contact: <sip:{self.user}@127.0.0.1:{self.port}>"]
            answer = ""
            if method == "INVITE":
                if call not in self.calls:
                    self.calls[call] = Call(self.frequency)
                    self.incoming.put((headers, self.calls[call]))
                self.calls[call].connect(body)
                answer = self.calls[call].sdp()
                reply.append("Content-Type: application/sdp")
            elif method in ("BYE", "CANCEL") and call in self.calls:
                self.calls[call].ended.set()
            self.put("\r\n".join([*reply, f"Content-Length: {len(answer)}", "", answer]))

    def request(self, method, target, call, number, to_tag="", body="", auth="",
                expires=300):
        to = f"<sip:{target}@127.0.0.1>" + (f";tag={to_tag}" if to_tag else "")
        lines = [
            f"{method} sip:{target + '@' if method != 'REGISTER' else ''}127.0.0.1 SIP/2.0",
            f"Via: SIP/2.0/UDP 127.0.0.1:{self.port};branch=z9hG4bK{secrets.token_hex(8)};rport",
            "Max-Forwards: 70", f"From: <sip:{self.user}@127.0.0.1>;tag={self.tag}",
            f"To: {to}", f"Call-ID: {call}", f"CSeq: {number} {method}",
            f"Contact: <sip:{self.user}@127.0.0.1:{self.port}>",
            "Allow: INVITE, ACK, CANCEL, BYE, OPTIONS, NOTIFY"]
        if method == "REGISTER":
            lines.append(f"Expires: {expires}")
        if auth:
            lines.append(auth)
        if body:
            lines.append("Content-Type: application/sdp")
        self.put("\r\n".join([*lines, f"Content-Length: {len(body)}", "", body]))

    def authorize(self, method, target, headers, code):
        challenge = headers["www-authenticate" if code == 401
                            else "proxy-authenticate"][0]
        realm, nonce = (re.search(rf'{n}="([^"]*)"', challenge)[1]
                        for n in ("realm", "nonce"))
        opaque = re.search(r'opaque="([^"]*)"', challenge)
        uri = "sip:127.0.0.1" if method == "REGISTER" else f"sip:{target}@127.0.0.1"
        once = secrets.token_hex(4)

        def md5(text):
            return hashlib.md5(text.encode()).hexdigest()

        response = md5(":".join([
            md5(f"{self.user}:{realm}:{self.secret}"), nonce, "00000001", once,
            "auth", md5(f"{method}:{uri}")]))
        name = "Authorization" if code == 401 else "Proxy-Authorization"
        return (f'{name}: Digest username="{self.user}", realm="{realm}", '
                f'nonce="{nonce}", uri="{uri}", response="{response}", '
                f'algorithm=MD5, qop=auth, nc=00000001, cnonce="{once}"'
                + (f', opaque="{opaque[1]}"' if opaque else ""))

    def register(self, expires=300):
        call, auth = secrets.token_hex(8), ""
        for number in (1, 2):
            box = self.answers[call, number] = queue.Queue()
            self.request("REGISTER", self.user, call, number, auth=auth, expires=expires)
            code, headers, _ = box.get(timeout=10)
            if code != 401:
                break
            auth = self.authorize("REGISTER", self.user, headers, code)
        return code

    def dial(self, target):
        """Call object; its status is the last answer of the server"""
        name, sound = secrets.token_hex(8), Call(self.frequency)
        self.calls[name] = sound
        sound.phone, sound.name, sound.target = self, name, target

        def work():
            auth = ""
            for number in (1, 2):
                box = self.answers[name, number] = queue.Queue()
                self.request("INVITE", target, name, number, body=sound.sdp(), auth=auth)
                code = 100
                while code < 200:
                    code, headers, body = box.get(timeout=60)
                    if body:
                        sound.connect(body)
                tag = re.search(r"tag=([^;>]+)", headers["to"][0])[1]
                self.request("ACK", target, name, number, to_tag=tag)
                if code not in (401, 407):
                    break
                auth = self.authorize("INVITE", target, headers, code)
            sound.status, sound.tag = code, tag
            sound.answered.set()
            # the server repeats the answer when an ACK is lost
        threading.Thread(target=work, daemon=True).start()
        return sound

    def hangup(self, sound):
        box = self.answers[sound.name, 9] = queue.Queue()
        self.request("BYE", sound.target, sound.name, 9, to_tag=sound.tag)
        code = box.get(timeout=10)[0]
        sound.ended.set()
        return code

    def pick(self, seconds, text):
        try:
            return self.incoming.get(timeout=seconds)
        except queue.Empty:
            fail(text)


def talk(caller, target, callee, text):
    """Call, check the sound in both directions, hang up"""
    out = caller.dial(target)
    _, into = callee.pick(25, f"{text}: no ring")
    if not out.answered.wait(20) or out.status != 200:
        fail(f"{text}: {out.status}")
    if not into.hears(caller.frequency) or not out.hears(callee.frequency):
        fail(f"{text}: no sound")
    time.sleep(1)
    caller.hangup(out)
    if not into.ended.wait(10):
        fail(f"{text}: the other side did not end")
    step(text)


def calls():
    one, two = (Phone(n, DATA["extensions"][n], f)
                for n, f in ((ONE, 440), (TWO, 1000)))
    for phone in (one, two):
        if phone.register() != 200:
            fail(f"{phone.user} not registered")
    step("two phones registered")

    talk(one, TWO, two, "call between extensions, sound in both directions")
    talk(two, DATA["group"], one, "ring group")
    talk(one, DATA["queue"], two, "queue")

    out = one.dial(DATA["menu"])
    if not out.answered.wait(30) or out.status != 200:
        fail(f"menu: {out.status}")
    time.sleep(2)
    out.digits.put(1)
    _, into = two.pick(25, "menu: the choice did not ring")
    if not into.hears(440) or not out.hears(1000):
        fail("menu: no sound")
    one.hangup(out)
    step("menu with a choice by key")

    out = one.dial("*" + THREE)
    if not out.answered.wait(20) or out.status != 200:
        fail(f"voicemail: {out.status}")
    time.sleep(24)      # the greeting, then the message
    one.hangup(out)
    box = f"/var/spool/asterisk/voicemail/default/{THREE}/INBOX"
    wait(lambda: os.path.isdir(box) and any(
        n.lower().endswith(".wav") and os.path.getsize(f"{box}/{n}") > 5000
        for n in os.listdir(box)), 15, "voicemail: no message")
    step("voicemail")

    row = wait(lambda: run(
        "mariadb", "asteriskcdrdb", "-N", "-e",
        "SELECT recordingfile FROM cdr WHERE src='%s' AND dst='%s' AND"
        " disposition='ANSWERED' AND recordingfile<>'' LIMIT 1" % (ONE, TWO)),
        20, "call list: recorded call not found")
    found = run("find", "/var/spool/asterisk/monitor", "-name", row)
    if not found or os.path.getsize(found) < 20000:
        fail("recording missing")
    step("call list and recording")

    for phone in (one, two):
        phone.register(expires=0)

    # strangers
    if Phone(ONE, "wrong", 440).register() not in (401, 403):
        fail("wrong password accepted")
    stranger = Phone("stranger", "x", 440)
    out = stranger.dial(TWO)
    out.answered.wait(15)
    if out.status not in (401, 403, 404):
        fail(f"anonymous call: {out.status}")
    if not re.search(r"Matched: .*[1-9]\d* matched|, [1-9]\d* matched", run(
            "fail2ban-regex", "/var/log/asterisk/fail2ban", "asterisk")):
        fail("fail2ban does not see the wrong SIP password")
    step("wrong password and anonymous call refused")


# --- web pages

class Browser:
    def __init__(self, address="127.0.0.1"):
        self.address = address
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=TLS),
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def get(self, path, data=None, **headers):
        base = f"https://{self.address}"
        request = urllib.request.Request(
            base + path, data and urllib.parse.urlencode(data).encode(),
            {"Referer": base + path, **{k.replace("_", "-"): v
                                        for k, v in headers.items()}})
        try:
            with self.opener.open(request, timeout=60) as answer:
                return answer.status, answer.read().decode(errors="replace")
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode(errors="replace")


def pages():
    address = os.environ.get("TKL_TEST_ADDRESS")
    if address and Browser(address).get("/admin/config.php")[0] != 403:
        fail("administration open outside the local network")
    if Browser().get("/admin/config.php", X_Forwarded_For="192.0.2.1")[0] != 403:
        fail("administration open through a proxy")
    for name in ("bootstrap.php", "modules/core/functions.inc.php",
                 "modules/core/install.php", "modules/core/module.xml",
                 "libraries/utility.functions.php"):
        if Browser().get(f"/admin/{name}")[0] != 403:
            fail(f"internal file open: {name}")

    browser = Browser()
    browser.get("/admin/config.php")
    page = browser.get("/admin/config.php",
                       {"username": "admin", "password": "wrong"})[1]
    if "logout" in page.lower():
        fail("wrong password accepted in the administration")
    code, page = browser.get("/admin/config.php",
                             {"username": "admin", "password": PASSWORD})
    if code != 200 or "logout" not in page.lower():
        fail(f"login in the administration: {code}")
    for name in ("extensions", "queues", "ivr", "ringgroups", "sipsettings",
                 "modules", "userman", "certman", "cdr", "backup", "logfiles_settings"):
        code, page = browser.get(f"/admin/config.php?display={name}")
        wrong = re.search(r'class="Whoops|Fatal error|SQLSTATE|</b> on line', page)
        if code != 200 or wrong or "select the default locales" in page:
            fail(f"page {name}: {code} {wrong}")
    answer = json.loads(browser.get("/admin/ajax.php?command=reload",
                                    {"command": "reload"})[1])
    if not answer.get("status"):
        fail(f"Apply Config: {answer}")
    step("administration: login, pages, Apply Config, closed from outside")

    browser = Browser()
    page = browser.get("/ucp/index.php")[1]
    token = re.search(r'name="token" value="([^"]+)"', page)
    if not token:
        fail("user panel without login page")
    form = {"token": token[1], "username": DATA["user"], "quietmode": "1",
            "module": "User", "command": "login", "password": "wrong"}
    if json.loads(browser.get("/ucp/index.php", form)[1]).get("status"):
        fail("wrong password accepted in the user panel")
    form["password"] = DATA["password"]
    code, answer = browser.get("/ucp/index.php", form)
    if not json.loads(answer).get("status"):
        fail(f"login in the user panel: {code} {answer[:200]}")
    page = browser.get("/ucp/index.php")[1]
    if "logout" not in page.lower():
        fail("user panel not open after the login")
    found = run("fail2ban-regex", "/var/log/asterisk/freepbx_security.log",
                "turnkey-pbx-web")
    if not re.search(r", [2-9]\d* matched|, 1\d+ matched", found):
        fail("fail2ban does not see the wrong web passwords")
    step("user panel: login")


def fixture(action):
    return run("runuser", "-u", "asterisk", "--", "php", f"{HERE}/fixture.php",
               action, input=json.dumps(DATA))


def main():
    try:
        fixture("make")
        run("fwconsole", "reload")
        wait(lambda: ONE in engine("pjsip show endpoints"), 20, "no extensions")
        calls()
        pages()
    finally:
        fixture("remove")
        run("fwconsole", "reload")
    step("all right")


if __name__ == "__main__":
    main()
