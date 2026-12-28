import re
from difflib import SequenceMatcher
import pandas as pd
import streamlit as st

# Feld: (Titel, Stichwörter in der Frage). Reihenfolge = Priorität beim Erkennen.
FIELDS = {
    "aufbau": ("Aufbautage", r"aufbau"),
    "erkl": ("Erfahrung Installation", r"install|erklär"),
    "rep": ("Erfahrung Reparatur", r"reparat|reparier"),
    "partner": ("Wunschpartner", r"partner|mit wem|zusammen"),
    "doppel": ("Doppelschicht", r"doppel"),
    "count": ("Wunschanzahl", r"wie ?viele|anzahl|wie oft"),
    "block": ("Blockschichten", r"\bnicht\b|block|sperr|verhindert|keine zeit"),
    "wish": ("Wunschschichten", r"wunsch|wann|schicht"),
    "name": ("Name", r"name|wie hei|wer bist"),
}
DAY = r"\b(mo|di|mi|do|fr|sa|so)(?:\b|ntag|enstag|ttwoch|nnerstag|eitag|mstag|nnabend|nnt)"

def guess_shifts(text, labels):
    t = text.lower()
    day = re.search(DAY, t)
    if not day:
        return []
    days = ["mo", "di", "mi", "do", "fr", "sa", "so"]
    rng = re.search(r"\b(\d{1,2})(?::\d\d)?\s*(?:uhr\s*)?(?:-|–|bis)\s*(\d{1,2})", t)
    one = re.search(r"\b(\d{1,2})(?::\d\d|\s*(?:uhr|h\b))", t)
    if rng:
        start, end = int(rng[1]), int(rng[2])
        end += 24 if end <= start else 0
    elif one:
        start, end = int(one[1]), int(one[1]) + 1
    else:
        return [l for l in labels if l[:2].lower() == day[1]]
    hits = []
    for l in labels:  # alle Schichten, die im Zeitraum beginnen (auch nach Mitternacht)
        offset = (days.index(l[:2].lower()) - days.index(day[1])) % 7
        if offset < 2 and start <= offset * 24 + int(l[3:5]) < end:
            hits.append(l)
    return hits

def guess_level(text):
    t = text.lower().strip()
    if t.isdigit():
        return min(max(int(t) - 1, 0), 2)
    if re.search(r"unsicher|newbie|neu|nein|kein|nie\b|nicht|wenig", t):
        return 0
    if re.search(r"teil|etwas|bisschen|schon|mittel|fortgeschr|okay|\bok\b", t):
        return 1
    return 2 if re.search(r"alt|sehr|profi|viel|ja|sicher", t) else 0

def simplify(name):
    n = name.lower().strip().replace("ck", "k").replace("d", "t")
    return re.sub(r"(.)\1", r"\1", n)

def guess_name(text, names):
    """Ähnlichster Name (Loddi -> Lotti, Nick -> Niklas), sonst None."""
    def score(n):
        a, b = simplify(text), simplify(n)
        prefix = 0.1 if a[:3] == b[:3] else 0
        return SequenceMatcher(None, a, b).ratio() + prefix
    best = max(names, key=score, default=None)
    return best if best and score(best) >= 0.65 else None

def split_names(cell):
    return [v.strip() for v in re.split(r"[,;/&+\n]|\bund\b|\boder\b", cell) if v.strip()]

def split(cell):
    return [v.strip() for v in re.split(r"[;\n]|,\s*(?=[A-Za-zÄÖÜ])", cell) if v.strip()]

def render(labels, inst, rep):
    st.caption("In Google Sheets: Datei → Herunterladen → CSV. Die Datei hier hochladen.")
    file = st.file_uploader("Formular-Antworten", type="csv")
    url = st.text_input("Oder Link zum Sheet (nur wenn per Link lesbar, dann sieht ihn jeder mit Link)")
    try:
        if file:
            file.seek(0)
            df = pd.read_csv(file, dtype=str)
        elif url:
            sheet = re.search(r"/d/([\w-]+)", url)[1]
            gid = re.search(r"gid=(\d+)", url)
            df = pd.read_csv(f"https://docs.google.com/spreadsheets/d/{sheet}/export?format=csv"
                             f"&gid={gid[1] if gid else 0}", dtype=str)
        else:
            return
    except Exception as err:
        st.error(f"Konnte die Daten nicht lesen: {err}")
        return
    df = df.fillna("")
    cols, used, col = list(df.columns), set(), {}
    tag = hash(tuple(cols))

    st.markdown("**1. Welche Frage ist was?** (automatisch erkannt, bitte prüfen)")
    for field, (title, pattern) in FIELDS.items():
        guess = next((c for c in cols if c not in used and "zeitstempel" not in c.lower()
                      and re.search(pattern, c.lower())), None)
        used.add(guess)
        col[field] = st.selectbox(title, [None] + cols, index=cols.index(guess) + 1 if guess else 0,
                                  format_func=lambda c: c or "— nicht vorhanden —", key=f"col_{field}_{tag}")
    if not col["name"]:
        st.warning("Bitte die Spalte mit dem Namen auswählen.")
        return

    st.markdown("**2. Antworten zuordnen**")
    shift_map, level_map = {}, {}
    for a in sorted({a for f in ("wish", "block") if col[f] for c in df[col[f]] for a in split(c)}):
        shift_map[a] = st.multiselect(f"„{a}“ bedeutet", labels, default=guess_shifts(a, labels),
                                      key=f"map_{a}_{hash(tuple(labels))}")
    for f, levels in (("erkl", inst), ("rep", rep)):
        for a in sorted({c for c in df[col[f]] if c}) if col[f] else []:
            level_map[f, a] = st.selectbox(f"{FIELDS[f][0]}: „{a}“", levels, index=guess_level(a), key=f"{f}_{a}")
    empty = [a for a, v in shift_map.items() if not v]
    if empty:
        st.warning("Ohne Schicht (werden ignoriert): " + ", ".join(empty))

    names = sorted({n.strip() for n in df[col["name"]] if n.strip()})
    exact = {n.lower(): n for n in names}
    partner_map = {}
    answers = sorted({a for v in df[col["partner"]] for a in split_names(v)}) if col["partner"] else []
    unclear = [a for a in answers if a.lower() not in exact]
    if unclear:
        st.markdown("**3. Wunschpartner prüfen** (keine exakte Übereinstimmung)")
    for a in answers:
        if a in unclear:
            guess = guess_name(a, names)
            partner_map[a] = st.selectbox(
                f"Wunschpartner „{a}“ ist", [None] + names, index=names.index(guess) + 1 if guess else 0,
                format_func=lambda n: n or "— niemand —", key=f"partner_{a}_{tag}")
        else:
            partner_map[a] = exact[a.lower()]

    if not st.button("✅ Übernehmen (ersetzt die Personenliste)", type="primary"):
        return
    people, choices = {}, {}
    for r in df.to_dict("records"):
        get = lambda f: r[col[f]].strip() if col[f] else ""
        name = get("name")
        if not name:
            continue
        nums = [int(n) for n in re.findall(r"\d+", get("count"))]
        d = get("doppel").lower()
        a = get("aufbau").lower()
        number = re.search(r"\d+", a)
        aufbau = (int(number[0]) if number else
                  len(re.findall(DAY, a)) or (1 if re.search(r"\bja\b", a) else 0))
        people[name.lower()] = {  # bei doppelter Abgabe zählt die letzte
            "Name": name,
            "Erklaeren": level_map.get(("erkl", get("erkl")), inst[0]),
            "Reparatur": level_map.get(("rep", get("rep")), rep[0]),
            "Wunschanzahl": "-".join(map(str, sorted({min(nums), max(nums)}))) if nums else None,
            "Wunschpartner": ", ".join(dict.fromkeys(partner_map[a] for a in split_names(get("partner")) if partner_map[a])),
            "Doppelschicht": "Nein" if "nein" in d else "Ja" if re.search(r"\bja\b", d) else "Egal",
            "Aufbau_Tage": aufbau}
        for f in ("wish", "block"):
            choices[f"{f}_{name}"] = sorted({l for a in split(get(f)) for l in shift_map[a]},
                                            key=labels.index)
    st.session_state.people_df = pd.DataFrame(list(people.values())).astype(
        {"Wunschanzahl": "string"})
    st.session_state.pop("people", None)
    st.session_state.update(choices)
    st.session_state.imported = len(people)
    st.rerun()
