"""Offline Kerala place search. The matching model covers the pilot corridor."""
import json
from pathlib import Path
from matching import STOPS, SPURS

CORRIDOR = set(STOPS) | set(SPURS)
districts = {"Kochi Airport":"Ernakulam", "Angamaly":"Ernakulam", "Chalakudy":"Thrissur",
             "Thrissur":"Thrissur", "Thrissur East":"Thrissur", "Perinthalmanna":"Malappuram",
             "Nilambur":"Malappuram"}
with Path(__file__).with_name("kerala-places.json").open(encoding="utf-8") as file:
    offices = json.load(file)
labels = set()
for name, district, pin in offices:
    if districts.get(name) != district:
        labels.add(f"{name}, {district} {pin}")
labels.update(f"{district}, {district}" for district in {d for _,d,_ in offices} if district not in CORRIDOR)
labels.update(["Kochi, Ernakulam","Thiruvananthapuram Airport, Thiruvananthapuram",
               "Kozhikode Airport, Malappuram","Kannur Airport, Kannur"])
PLACES = [*STOPS, *SPURS, *sorted(labels)]
VALID = set(PLACES)
