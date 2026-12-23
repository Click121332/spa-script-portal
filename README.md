# SPA Script Portal

Staff portal for SouthPacific (SPA), a Roblox airline.

## Run it

    python3 server.py

Then open port 8080. The first run creates the admin account `Andrew` with the starter password `1234`. Change it with **New password** in the admin portal before you make the port public.

- Admins land on the crew manifest, where they add, ground and remove people.
- Staff land on `home.html`, which is blank for now.

GitHub Pages can show the login screen, but sign-in needs `server.py` running.

Accounts are stored in `data/`, which git ignores. Do not commit that folder, and do not put passwords or secret keys in this repository.
