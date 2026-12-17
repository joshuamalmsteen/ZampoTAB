import copy

TUNINGS = {
    "Zampoña (Sol Mayor / Mi Menor)": {
        "key_sig": "1#",
        "arka": {
            1: ("Si5", 83, 13), 2: ("Sol5", 79, 11), 3: ("Mi5", 76, 9), 4: ("Do5", 72, 7),
            5: ("La4", 69, 5), 6: ("Fa#4", 66, 3), 7: ("Re4", 62, 1), 8: ("Si3", 59, -1)
        },
        "ira": {
            1: ("La5", 81, 12), 2: ("Fa#5", 78, 10), 3: ("Re5", 74, 8), 4: ("Si4", 71, 6),
            5: ("Sol4", 67, 4), 6: ("Mi4", 64, 2), 7: ("Do4", 60, 0)
        },
    },
    "Zampoña (Fa Mayor / Re Menor)": {
        "key_sig": "1b",
        "arka": {
            1: ("La5", 81, 12), 2: ("Fa5", 77, 10), 3: ("Re5", 74, 8), 4: ("Sib4", 70, 6),
            5: ("Sol4", 67, 4), 6: ("Mi4", 64, 2), 7: ("Do4", 60, 0), 8: ("La3", 57, -2)
        },
        "ira": {
            1: ("Sol5", 79, 11), 2: ("Mi5", 76, 9), 3: ("Do5", 72, 7), 4: ("La4", 69, 5),
            5: ("Fa4", 65, 3), 6: ("Re4", 62, 1), 7: ("Sib3", 58, -1)
        },
    },
    "Zampoña (Mib Mayor / Do Menor)": {
        "key_sig": "3b",
        "arka": {
            1: ("Sol5", 79, 11), 2: ("Mib5", 75, 9), 3: ("Do5", 72, 7), 4: ("Lab4", 68, 5),
            5: ("Fa4", 65, 3), 6: ("Re4", 62, 1), 7: ("Sib3", 58, -1), 8: ("Sol3", 55, -3)
        },
        "ira": {
            1: ("Fa5", 77, 10), 2: ("Re5", 74, 8), 3: ("Sib4", 70, 6), 4: ("Sol4", 67, 4),
            5: ("Mib4", 63, 2), 6: ("Do4", 60, 0), 7: ("Lab3", 56, -2)
        },
    }
}

CHROMATIC_NOTES = [
    ("Do6", 84, 14), ("Si5", 83, 13), ("Sib5", 82, 13), ("La5", 81, 12), ("Sol#5", 80, 11),
    ("Sol5", 79, 11), ("Fa#5", 78, 10), ("Fa5", 77, 10), ("Mi5", 76, 9), ("Mib5", 75, 9),
    ("Re5", 74, 8), ("Do#5", 73, 7), ("Do5", 72, 7), ("Si4", 71, 6), ("Sib4", 70, 6),
    ("La4", 69, 5), ("Sol#4", 68, 4), ("Sol4", 67, 4), ("Fa#4", 66, 3), ("Fa4", 65, 3),
    ("Mi4", 64, 2), ("Mib4", 63, 2), ("Re4", 62, 1), ("Do#4", 61, 0), ("Do4", 60, 0),
    ("Si3", 59, -1), ("Sib3", 58, -1), ("La3", 57, -2)
]

DURATIONS = [
    ("Redonda", 4.0, "𝅝", "𝄻"),
    ("Blanca", 2.0, "𝅗𝅥", "𝄼"),
    ("Negra", 1.0, "♩", "𝄽"),
    ("Corchea", 0.5, "♪", "𝄾"),
    ("Semicorchea", 0.25, "𝅘𝅥𝅯", "𝄿"),
    ("Fusa", 0.125, "𝅘𝅥𝅰", "𝅀"),
]

SIKU_REGISTERS = {
    "Chili (Chuli)": {"shift": 12, "clef": "G8va"},
    "Siku (Malta)":  {"shift": 0,  "clef": "G"},
    "Zanka (Basto)": {"shift": -12, "clef": "G8vb"},
    "Toyo":          {"shift": -24, "clef": "F8vb"},
}

TRACK_COLORS = ["#42A5F5", "#EF5350", "#66BB6A", "#FFA726", "#AB47BC", "#26C6DA"]

class NoteEvent:
    def __init__(self, row=None, tube=None, duration=1.0, dotted=False, phrase_break=False, is_rest=False, glissando=False, tied=False, triplet=False):
        self.row = row
        self.tube = tube
        self.duration = duration
        self.dotted = dotted
        self.phrase_break = phrase_break
        self.is_rest = is_rest
        self.glissando = glissando
        self.tied = tied
        self.triplet = triplet

    def effective_duration(self):
        d = self.duration * 1.5 if self.dotted else self.duration
        if getattr(self, "triplet", False):
            d *= (2.0 / 3.0)
        return d

    def to_dict(self):
        return {
            "row": self.row, "tube": self.tube, "duration": self.duration,
            "dotted": self.dotted, "phrase_break": self.phrase_break,
            "is_rest": self.is_rest, "glissando": self.glissando, "tied": self.tied, "triplet": getattr(self, "triplet", False)
        }

    @staticmethod
    def from_dict(d):
        return NoteEvent(
            d.get("row"), d.get("tube"), d.get("duration", 1.0),
            d.get("dotted", False), d.get("phrase_break", False),
            d.get("is_rest", False), d.get("glissando", False), d.get("tied", False), d.get("triplet", False)
        )

class Track:
    def __init__(self, name, color="#42A5F5", tuning_name="Zampoña (Sol Mayor / Mi Menor)", tube_layout="7+6", register_name="Siku (Malta)"):
        self.name = name
        self.color = color
        self.tuning_name = tuning_name
        self.tube_layout = tube_layout
        self.register_name = register_name
        self.muted = False
        self.solo = False
        self.volume = 100
        self.pan = 64
        self.custom_map = copy.deepcopy(TUNINGS[tuning_name])
        self.overrides = {"arka": set(), "ira": set()}
        self.time_sigs = {1: (4, 4)}
        self.events = [NoteEvent()]

    def reset_tuning(self, tuning_name):
        self.tuning_name = tuning_name
        self.custom_map = copy.deepcopy(TUNINGS[tuning_name])
        self.overrides = {"arka": set(), "ira": set()}

    def set_tube_note(self, row, tube, note_tuple):
        self.custom_map[row][tube] = note_tuple
        base_note = TUNINGS[self.tuning_name][row].get(tube)
        if base_note == note_tuple:
            self.overrides[row].discard(tube)
        else:
            self.overrides[row].add(tube)

    def to_dict(self):
        cmap = {
            "key_sig": self.custom_map["key_sig"],
            "arka": {str(k): list(v) for k, v in self.custom_map["arka"].items()},
            "ira": {str(k): list(v) for k, v in self.custom_map["ira"].items()}
        }
        ts_dict = {str(k): list(v) for k, v in getattr(self, "time_sigs", {1: (4, 4)}).items()}
        return {
            "name": self.name, "color": self.color, "tuning_name": self.tuning_name,
            "tube_layout": self.tube_layout, "register_name": getattr(self, "register_name", "Siku (Malta)"), "muted": getattr(self, "muted", False), "solo": getattr(self, "solo", False), "volume": getattr(self, "volume", 100), "pan": getattr(self, "pan", 64), "custom_map": cmap,
            "overrides": {"arka": list(self.overrides["arka"]), "ira": list(self.overrides["ira"])},
            "time_sigs": ts_dict,
            "events": [e.to_dict() for e in self.events]
        }

    @staticmethod
    def from_dict(d):
        t = Track(d["name"], d.get("color", "#42A5F5"), d["tuning_name"], d.get("tube_layout", "7+6"), d.get("register_name", "Siku (Malta)"))
        cmap = d.get("custom_map")
        if cmap:
            t.custom_map = {
                "key_sig": cmap["key_sig"],
                "arka": {int(k): tuple(v) for k, v in cmap["arka"].items()},
                "ira": {int(k): tuple(v) for k, v in cmap["ira"].items()}
            }
        ov = d.get("overrides", {})
        t.overrides = {"arka": set(ov.get("arka", [])), "ira": set(ov.get("ira", []))}
        ts_raw = d.get("time_sigs", {"1": [4, 4]})
        t.time_sigs = {int(k): tuple(v) for k, v in ts_raw.items()}
        t.muted = d.get("muted", False)
        t.solo = d.get("solo", False)
        t.volume = d.get("volume", 100)
        t.pan = d.get("pan", 64)
        t.events = [NoteEvent.from_dict(e) for e in d.get("events", [])]
        return t
