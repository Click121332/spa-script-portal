# SPA Script Portal

Staff portal for SouthPacific (SPA), a Roblox airline.

## Run it

    python3 server.py

Then open port 8080. The first run creates the admin account `Andrew` with the starter password `1234`. Change it with **New password** in the admin portal before you make the port public.

- Admins land on the crew manifest, where they add, ground and remove people.
- Staff land on `home.html` and pick Flight Deck, Cabin Crew, Security or Ground Crew. They can only open the sections an admin ticked for them, and the server checks this every time.
- Admins write scripts at `/scripts`. They show up in the section with Copy buttons (`section.html`).
- Scripts are grouped into phases such as Preflight. Admins can add their own.
- Words in braces, such as `{destination}` or `{weather}`, are filled in from the flight details staff type in. Any other word, such as `{meal}`, becomes its own box to fill in.
- **Download backup** on the scripts page saves every script to a file. Accounts are not included.

Weather comes from [Open-Meteo](https://open-meteo.com/) (CC BY 4.0), which is free for non-commercial use.

GitHub Pages can show the login screen, but sign-in needs `server.py` running.

Accounts and scripts are stored in `data/`, which git ignores. Do not commit that folder, and do not put passwords or secret keys in this repository.
