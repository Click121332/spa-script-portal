"""Starter content. Words in {braces} are filled in from the flight details."""

PHASES = {
    "flight": ["Preflight", "Boarding", "Taxi", "Takeoff", "Cruise", "Descent", "Landing", "Arrival"],
    "cabin": ["Preflight", "Boarding", "Safety demo", "Takeoff", "In-flight service", "Descent", "Arrival"],
    "security": ["Opening", "Check-in", "Screening", "At the gate", "Problems"],
    "ground": ["Before arrival", "Unloading", "Loading", "Pushback"],
}

SCRIPTS = [dict(zip(("section", "phase", "title", "text"), row)) for row in [
    ("flight", "Preflight", "Crew briefing", "{Greeting} crew, this is {captain}. Today we're flying {flight number} from {from} to {destination}.\nWe leave from gate {gate} at {departure time} on the {aircraft}.\nThe weather in {destination} is {weather}, {temperature}.\nPlease finish your checks and tell me when your area is ready."),
    ("flight", "Boarding", "Welcome from the flight deck", "{Greeting}, ladies and gentlemen. This is {captain}, your captain on flight {flight number} to {destination}.\nOur flight time today is about {flight time}.\nIt's currently {weather} and {temperature} in {destination}.\nThank you for flying SouthPacific."),
    ("flight", "Taxi", "Doors and taxi", "Cabin crew, arm doors and cross-check.\nLadies and gentlemen, we're starting our taxi to the runway. Please stay seated with your seatbelt fastened."),
    ("flight", "Takeoff", "Takeoff call", "Cabin crew, please take your seats for takeoff."),
    ("flight", "Cruise", "Cruise update", "Ladies and gentlemen, we've reached our cruising altitude.\nYou may now move around the cabin. When you're seated, please keep your seatbelt fastened."),
    ("flight", "Descent", "Starting descent", "Ladies and gentlemen, we've started our descent into {destination}.\nThe local time is {local time}, and the weather is {weather} at {temperature}, with winds of {wind}.\nCabin crew, prepare the cabin for landing."),
    ("flight", "Landing", "Landing call", "Cabin crew, please take your seats for landing."),
    ("flight", "Arrival", "At the gate", "Welcome to {destination}. The local time is {local time}.\nCabin crew, disarm doors and cross-check.\nThank you for flying SouthPacific. We hope to see you again soon."),
    ("cabin", "Preflight", "Cabin ready", "Cabin checks are complete for flight {flight number}.\nThe cabin is ready for boarding."),
    ("cabin", "Boarding", "Welcome aboard", "{Greeting}, and welcome aboard SouthPacific flight {flight number} to {destination}.\nMy name is {my name}, and I'm one of your cabin crew today.\nPlease find your seat, put your bags away and fasten your seatbelt."),
    ("cabin", "Safety demo", "Safety demonstration", "Ladies and gentlemen, please watch as we show you the safety features of this {aircraft}.\nTo fasten your seatbelt, push the metal end into the buckle. To open it, lift the flap.\nTake a moment to find your nearest exit. It may be behind you.\nIf oxygen masks drop, put on your own mask before helping others.\nYour life vest is under your seat. Only inflate it once you're outside the aircraft.\nThank you for your attention."),
    ("cabin", "Takeoff", "Cabin secure", "Please check that your seat is upright, your tray table is up and your seatbelt is fastened.\nWe'll be taking off shortly."),
    ("cabin", "In-flight service", "Food and drinks", "Ladies and gentlemen, we're starting our food and drink service.\nToday we're serving {meal}.\nPlease let a crew member know what you'd like."),
    ("cabin", "Descent", "Prepare for landing", "Ladies and gentlemen, we'll be landing in {destination} soon.\nPlease go back to your seat, put your tray table up and fasten your seatbelt."),
    ("cabin", "Arrival", "Goodbye", "Welcome to {destination}, where it's {weather} and {temperature}.\nPlease stay seated until the seatbelt sign is off.\nThank you for flying SouthPacific, and enjoy your stay."),
    ("security", "Opening", "Security is open", "Security is now open for flight {flight number} to {destination}.\nPlease have your boarding pass ready."),
    ("security", "Check-in", "Boarding pass check", "{Greeting}, may I see your boarding pass, please?\nThank you. Please go through to screening."),
    ("security", "Screening", "Screening steps", "Please put your bags on the belt.\nWalk through the scanner when I call you.\nYou're all clear. Your flight leaves from gate {gate}. Have a great trip."),
    ("security", "At the gate", "Final call", "This is the final call for flight {flight number} to {destination}.\nAll passengers, please go to gate {gate} now."),
    ("security", "Problems", "First warning", "Please follow the airport rules. This is your first warning.\nIf it happens again, I'll need to ask a manager for help."),
    ("ground", "Before arrival", "Stand ready", "Ground crew, please get ready for flight {flight number} at gate {gate}.\nThe stand is clear and the chocks are ready."),
    ("ground", "Unloading", "Chocks in", "Chocks are in and the cones are out.\nUnloading bags now."),
    ("ground", "Loading", "Bags loaded", "All bags for {destination} are loaded.\nThe cargo doors are closed and locked."),
    ("ground", "Pushback", "Ready to push", "Flight deck, this is ground at gate {gate}. We're ready for pushback.\nPlease confirm the parking brake is released.\nPushback complete. Please set the parking brake.\nHave a safe flight to {destination}."),
]]
