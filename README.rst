TurnKey PBX - Telephone system with web administration
======================================================

This appliance is a telephone system (PBX) for the local network: extensions,
voicemail, menus, queues, ring groups and call recording. It is made with the
free software telephone engine Asterisk® 22 LTS and the open source modules of
FreePBX® 17.

This appliance includes all the standard features in `TurnKey Core`_, and on top
of that:

- Asterisk 22 LTS, compiled from the signed source because Debian 13 does not have
  it. Phones and lines use SIP (PJSIP).
- The open source modules of FreePBX 17, checked with their signatures. No
  commercial module and no closed program.
- User panel (UCP) with voicemail, call list, recordings and browser phone.
- Voice prompts in English and Italian; others can be added from *Sound Languages*.
- Certificate of the appliance used for the web pages, for SIP over TLS and for the
  browser phone; reloaded when Confconsole gets a new one from Let's Encrypt.
- Confconsole menu *PBX*: status, public address, updates with a way back.

Credentials
-----------

*(passwords set at first boot)*

- Webmin, SSH, MySQL: username **root**
- Adminer: username **adminer**
- PBX administration: username **admin**

Use
---

- Administration: ``https://ADDRESS/admin``. At the first login it asks for language
  and time zone.
- User panel: ``https://ADDRESS``. Each extension can have a user, made in *User
  Management*.
- Phones: SIP server ADDRESS, UDP or TCP port 5060, TLS port 5061.
- No outgoing line is ready made: add a trunk and an outbound route.
- When phones or lines are on the other side of the router set the public address
  in Confconsole, *PBX*, *Public address*, and forward on the router UDP 5060 (or TCP
  5061) and UDP 10000-20000. A web reverse proxy does not carry calls.

Security
--------

- The administration opens only from private addresses, and not through a reverse
  proxy: networks in ``/etc/apache2/turnkey-pbx-admin.conf``. The user panel opens
  from everywhere.
- Anonymous calls are refused. Fail2ban blocks who tries SIP or web passwords.
- Every night the modules with known security faults are updated, with an email to
  the administrator. Other updates are only announced.
- Database, manager and REST interface have new passwords at the first boot, and
  answer on this machine only. The port of the browser phone (8089) is open and
  encrypted.
- Compiler and development files are installed because the user panel needs them at
  its updates, and to compile the updates of Asterisk.

Updates
-------

- ``turnkey-pbx-update --modules`` updates the modules, ``turnkey-pbx-update --engine``
  compiles the last Asterisk 22. The present state is saved before; if something
  does not work it comes back by itself. ``--rollback`` goes back by hand.
- Security updates of Debian are automatic, as in every TurnKey appliance.
- FreePBX 17 needs PHP 8.3, which comes from packages.sury.org.

Limits
------

- Sangoma supports FreePBX 17 on Debian 12 only, not on Debian 13.
- No G.729 and no DAHDI cards.

Changes to the original programs
--------------------------------

- Asterisk 22.12.0 has three corrections taken from its own branch 22, against a
  deadlock (asterisk#2278). They are in
  ``overlay/usr/local/lib/turnkey-pbx/asterisk-patches``.
- The FreePBX modules are the original signed ones, without changes.

Sounds
------

Italian voices: Carlo Flora, http://www.segreterietelefoniche.it. Music on hold:
OpSound artists, named in ``/var/lib/asterisk/moh``. Both have the licence Creative
Commons Attribution-ShareAlike 3.0.

Trademarks
----------

FreePBX® and Asterisk® are registered trademarks of Sangoma. The names are used
here only to say which programs the appliance contains. TurnKey PBX is an
independent project: it is not provided, sponsored or endorsed by Sangoma, and
Sangoma gives no support for it.

.. _TurnKey Core: https://www.turnkeylinux.org/core
