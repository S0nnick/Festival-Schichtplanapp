import datetime as dt
import json
import re
from pathlib import Path
import pandas as pd
import streamlit as st
import form_import
from ortools.sat.python import cp_model

INST = ["Newbie", "Fortgeschritten", "Alter Hase"]
REP = ["Unsicher", "Okay", "Sicher"]
DAYS = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]

st.set_page_config(page_title="Festival Schichtplaner", layout="wide")
st.title("🎪 xstage Festival Schichtplaner")

# ---------- Letzte Session ----------
SAVE = Path.home() / ".festival_schichtplaner.json"  # außerhalb des Repos

def restore(data):
    ss = st.session_state
    ss.days_df = pd.DataFrame([{
        "Tag": d.get("Tag") or DAYS[dt.date.fromisoformat(d["Datum"]).weekday()], "Beginn": dt.time.fromisoformat(d["Beginn"]),
        "Ende": dt.time.fromisoformat(d["Ende"]), "Schichten": int(float(d["Schichten"])),
        "Personen": int(float(d["Personen"]))} for d in data["days"]])
    old = {"Teilw. erfahren": 1, "Newbie": 0, "Alter Hase": 2}
    for p in data["people"]:
        p.pop("Wunsch_Min", None)
        p["Wunschanzahl"] = p.pop("Wunsch_Max", p.get("Wunschanzahl"))
        if p.get("Erklaeren") == "Teilw. erfahren":
            p["Erklaeren"] = INST[1]
        if p.get("Reparatur") in old:
            p["Reparatur"] = REP[old[p["Reparatur"]]]
    for p in data["people"]:  # alte Zahlenwerte als Text, ohne ".0"
        if isinstance(p.get("Wunschanzahl"), (int, float)):
            p["Wunschanzahl"] = str(int(p["Wunschanzahl"]))
    ss.people_df = pd.DataFrame(data["people"]).astype({"Wunschanzahl": "string"})
    ss.slot_saved, ss.glob_min = data["slots"], data["glob_min"]
    ss.update(data["choices"])

if "started" not in st.session_state:
    if SAVE.exists():
        st.subheader("Wie möchtest du starten?")
        a, b = st.columns(2)
        if a.button("▶️ Letzte Session fortsetzen", type="primary"):
            try:
                restore(json.loads(SAVE.read_text(encoding="utf-8")))
            except Exception as err:
                st.error(f"Speicherstand nicht lesbar ({SAVE}): {err}")
                st.stop()
        elif b.button("🆕 Mit Defaults beginnen"):
            SAVE.replace(SAVE.with_suffix(".bak"))  # alter Stand bleibt als Sicherung
        else:
            st.stop()
        st.session_state.started = True
        st.rerun()
    st.session_state.started = True

with st.sidebar:
    # ---------- Schichten ----------
    st.header("Schichten")
    st.caption("Jede Zeile ist ein Zeitfenster, das gleichmäßig in Schichten geteilt wird. "
               "Tag = Wochentag, an dem es beginnt. Ende vor Beginn = über Nacht. "
               "Derselbe Tag darf mehrfach vorkommen; bitte chronologisch eintragen.")
    if "days_df" not in st.session_state:
        st.session_state.days_df = pd.DataFrame(
            [{"Tag": t, "Beginn": dt.time(17), "Ende": dt.time(5), "Schichten": 3, "Personen": 3}
             for t in ("Fr", "Sa")])
    days = st.data_editor(st.session_state.days_df, num_rows="dynamic", key="days", column_config={
        "Tag": st.column_config.SelectboxColumn(options=DAYS, required=True),
        "Beginn": st.column_config.TimeColumn(format="HH:mm", required=True),
        "Ende": st.column_config.TimeColumn(format="HH:mm", required=True),
        "Schichten": st.column_config.NumberColumn(min_value=1, max_value=12, step=1, default=3),
        "Personen": st.column_config.NumberColumn(min_value=1, step=1, default=3)})
    if len(days.dropna()) < len(days):
        st.warning("Unvollständige Zeilen werden noch nicht berücksichtigt.")

    slots, seen = [], {}
    monday = dt.date(2001, 1, 1)  # Hilfsdatum, wird nie angezeigt
    for block_id, d in enumerate(days.dropna().to_dict("records")):
        if block_id == 0:
            first = DAYS.index(d["Tag"])
        day = monday + dt.timedelta(first + (DAYS.index(d["Tag"]) - first) % 7)
        start, end = dt.datetime.combine(day, d["Beginn"]), dt.datetime.combine(day, d["Ende"])
        if end <= start:
            end += dt.timedelta(days=1)
        n, req = int(d["Schichten"]), int(d["Personen"])
        step = (end - start) / n
        for i in range(n):
            a, b = start + i * step, start + (i + 1) * step
            label = f"{DAYS[a.weekday()]} {a:%H:%M}–{b:%H:%M}"
            seen[label] = seen.get(label, 0) + 1
            if seen[label] > 1:  # gleiche Zeit zweimal: durchnummerieren
                label += f" ({seen[label]})"
            slots.append({"Schicht": label, "start": a, "end": b, "day": block_id, "Personen": req,
                          "Reparatur_wichtig": False})
    for s in slots:
        s.update(st.session_state.get("slot_saved", {}).get(s["Schicht"], {}))
    slots.sort(key=lambda s: s["start"])
    if not slots:
        st.warning("Bitte mindestens ein Zeitfenster vollständig eintragen.")
        st.stop()

    st.session_state.glob_min = min(st.session_state.get("glob_min", 1), len(slots))
    glob_min = st.number_input("Globales Minimum: Schichten, die ALLE machen müssen", 0, len(slots), key="glob_min")

    st.subheader("Regeln an/aus")
    OPTS = {"wish": "Wunschschichten", "count": "Wunschanzahl", "mix": "Erfahrene und Newbies mischen",
            "balance": "Installationserfahrung gleich verteilen", "rep_marked": "Reparatur bei markierten Schichten",
            "partner": "Wunschpartner", "double": "Wunsch nach Doppelschicht",
            "rep_mix": "Reparatur-Mix in übrigen Schichten", "inst": "Installations-Mindestregel (hart)",
            "aufbau": "Aufbautage berücksichtigen", "few": "Vorrang bei wenigen Wünschen"}
    on = {}
    for k, title in OPTS.items():
        st.session_state.setdefault(f"opt_{k}", True)
        on[k] = st.toggle(title, key=f"opt_{k}")
    st.caption("Findet der Solver keine Lösung, hilft von diesen nur die Installations-Mindestregel. "
               "Die übrigen sind ohnehin nur Wünsche.")

    # Expertenmodus: eigene Gewichte statt fester Rangfolge
    WEIGHTS = {"over": ("Nicht mehr als gewünscht", 100), "wish": ("Wunschschichten", 60),
               "count": ("Wunschanzahl & Entlastung", 30), "aufbau": ("Aufbau-Vorrang bei Wunschschichten", 5),
               "marked": ("Reparatur bei markierten Schichten", 20), "mix": ("Erfahrene und Newbies mischen", 15),
               "partner": ("Wunschpartner", 10), "double": ("Doppelschicht-Wunsch", 5),
               "balance": ("Erfahrung gleich verteilen", 5), "rep_mix": ("Reparatur-Mix", 1)}

    def reset_weights():
        for k, (_, default) in WEIGHTS.items():
            st.session_state[f"w_{k}"] = default
        st.session_state.opt_expert = False

    for k, (_, default) in WEIGHTS.items():  # Werte auch bei ausgeblendeten Reglern behalten
        st.session_state[f"w_{k}"] = st.session_state.get(f"w_{k}", default)
    st.session_state.setdefault("opt_expert", False)
    with st.expander("⚖️ Gewichtung (Experten)"):
        st.warning("Eigene Gewichte ersetzen die feste Rangfolge. Viele kleine Wünsche können dann "
                   "einen wichtigen überstimmen. Harte Regeln bleiben bestehen.")
        expert = st.checkbox("Ich weiß, was ich tue", key="opt_expert")
        weights = {k: st.session_state[f"w_{k}"] for k in WEIGHTS}
        if expert:
            weights = {k: st.slider(title, 0, 100, key=f"w_{k}") for k, (title, _) in WEIGHTS.items()}
        st.button("↩️ Standard wiederherstellen", on_click=reset_weights)


tab_imp, tab_people, tab_slots, tab_plan = st.tabs(["📥 Formular-Import", "👥 Personen & Wünsche", "🕒 Schichtdetails", "📋 Plan"])
with tab_imp:
    form_import.render([s["Schicht"] for s in slots], INST, REP)
    if "imported" in st.session_state:
        st.success(f"{st.session_state.pop('imported')} Personen übernommen, siehe Tab „Personen & Wünsche“.")

with tab_slots:
    st.markdown("**Details pro Schicht** (werden zurückgesetzt, wenn du oben etwas änderst)")
    table = st.data_editor(
        pd.DataFrame(slots)[["Schicht", "Personen", "Reparatur_wichtig"]],
        disabled=["Schicht"], hide_index=True, key=f"slots_{hash(days.to_csv())}")
    for s, row in zip(slots, table.to_dict("records")):
        s.update(row)
        s["Min_Punkte"] = (int(s["Personen"]) + 1) // 2  # intern
    labels = [s["Schicht"] for s in slots]


with tab_people:
    # ---------- Personen ----------
    st.caption("Neue Zeile = neue Person.")
    if "people_df" not in st.session_state:
        names = ["Niklas", "Martin", "Pina", "Tim", "Csongor", "Leni", "Philipp", "Gereon", "Calvin", "Lotti"]
        st.session_state.people_df = pd.DataFrame(
            [{"Name": n, "Erklaeren": INST[2 if i < 4 else 1 if i < 7 else 0],
              "Reparatur": REP[2 if i < 2 else 1 if i < 5 else 0],
              "Wunschanzahl": None, "Wunschpartner": "",
              "Doppelschicht": "Egal", "Aufbau_Tage": 0} for i, n in enumerate(names)]
        ).astype({"Wunschanzahl": "string"})
    inst_col = st.column_config.SelectboxColumn("Installation", options=INST, default=INST[0], required=True)
    rep_col = st.column_config.SelectboxColumn(options=REP, default=REP[0], required=True)
    edited = st.data_editor(st.session_state.people_df, num_rows="dynamic", key="people", column_config={
        "Erklaeren": inst_col, "Reparatur": rep_col,
        "Wunschanzahl": st.column_config.TextColumn(help="Zahl oder Bereich, z. B. 2 oder 2-3"),
            "Aufbau_Tage": st.column_config.NumberColumn("Aufbautage", min_value=0, step=1, default=0),
        "Doppelschicht": st.column_config.SelectboxColumn(options=["Egal", "Ja", "Nein"], default="Egal")})
    people = [p for p in edited.to_dict("records") if pd.notna(p["Name"]) and str(p["Name"]).strip()]
    names = [str(p["Name"]).strip() for p in people]
    st.metric("Helfer", len(people))
    if not people or len({n.lower() for n in names}) < len(names):
        st.warning("Bitte Personen eintragen; Namen müssen eindeutig sein.")
        st.stop()

    st.subheader("Block- und Wunschschichten")
    for p, name in zip(people, names):
        with st.expander(name):
            blocked = []
            for field, title in (("block", "⛔ Blockschichten (hart)"), ("wish", "⭐ Wunschschichten")):
                key = f"{field}_{name}"
                options = [l for l in labels if l not in blocked]
                if key in st.session_state:  # ungültige Auswahl entfernen
                    st.session_state[key] = [v for v in st.session_state[key] if v in options]
                chosen = st.multiselect(title, options, key=key)
                p[field] = {labels.index(v) for v in chosen}
                if field == "block":
                    blocked = chosen


# Automatisch speichern (bei jeder Änderung)
state = {
    "days": days.dropna().astype(str).to_dict("records"),
    "slots": {r["Schicht"]: {k: r[k] for k in ("Personen", "Reparatur_wichtig")}
              for r in json.loads(table.to_json(orient="records"))},
    "people": json.loads(edited.to_json(orient="records")),
    "glob_min": glob_min,
    "choices": {f"{f}_{n}": st.session_state.get(f"{f}_{n}", []) for n in names for f in ("block", "wish")}
               | {f"opt_{k}": v for k, v in on.items()}
               | {f"w_{k}": v for k, v in weights.items()} | {"opt_expert": expert}}
tmp = SAVE.with_suffix(".tmp")
tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
tmp.replace(SAVE)

# ---------- Vorbereitung & Konflikt-Check ----------
P, S = range(len(people)), range(len(slots))
for p, name in zip(people, names):
    p["name"] = name
    p["e"], p["r"] = (l.index(p[k]) if p[k] in l else 0 for k, l in (("Erklaeren", INST), ("Reparatur", REP)))
    nums = [int(v) for v in re.findall(r"\d+", "" if pd.isna(p["Wunschanzahl"]) else str(p["Wunschanzahl"]))]
    lo = max([min(nums)] + [glob_min]) if nums else glob_min
    hi = max(nums + [lo])
    p["aufbau"] = 0 if pd.isna(p["Aufbau_Tage"]) else min(max(int(p["Aufbau_Tage"]), 0), 5)
    if not on["aufbau"]:
        p["aufbau"] = 0
    p["lo"], p["hi"] = lo, hi
    lower = [n.lower() for n in names]
    wanted = [w.lower() for w in form_import.split_names(str(p["Wunschpartner"] or ""))]
    p["partners"] = list(dict.fromkeys(lower.index(w) for w in wanted if w in lower and w != name.lower()))
    p["unknown"] = [w for w in wanted if w not in lower]
overlap = [(a, b) for a in S for b in S if a < b
           and slots[a]["start"] < slots[b]["end"] and slots[b]["start"] < slots[a]["end"]]

problems, hints = [], []
total = sum(int(s["Personen"]) for s in slots)
if glob_min * len(people) > total:
    problems.append(f"Globales Minimum braucht {glob_min * len(people)} Plätze, es gibt nur {total}.")
for s_i, s in enumerate(slots):
    free = [p for p in people if s_i not in p["block"]]
    if len(free) < s["Personen"]:
        problems.append(f"{s['Schicht']}: nur {len(free)} verfügbar, {s['Personen']} benötigt.")
    if on["inst"] and not any(p["e"] for p in free):
        problems.append(f"{s['Schicht']}: keine erfahrene Person verfügbar.")
    best = sum(sorted((p["e"] for p in free), reverse=True)[:int(s["Personen"])])
    if on["inst"] and best < s["Min_Punkte"]:
        problems.append(f"{s['Schicht']}: zu wenig Installationserfahrung verfügbar.")
    if s["Reparatur_wichtig"] and not any(p["r"] for p in free):
        hints.append(f"{s['Schicht']}: niemand mit Reparaturerfahrung verfügbar.")
for p in people:
    if len(slots) - len(p["block"]) < glob_min:
        problems.append(f"{p['name']}: zu viele Blockschichten für das globale Minimum.")
    for i in p["wish"] & p["block"]:
        hints.append(f"{p['name']}: {labels[i]} ist Wunsch und Block, Block gewinnt.")
    if p["unknown"]:
        hints.append(f"{p['name']}: Wunschpartner nicht gefunden: {', '.join(p['unknown'])}")
if sum(p["hi"] for p in people) < total:
    hints.append(f"{total} Plätze, aber alle zusammen wollen höchstens {sum(p['hi'] for p in people)} "
                 "Schichten: manche müssen mehr machen.")
with tab_plan:
    for msg in problems:
        st.error(msg)
    for msg in hints:
        st.info(msg)

    # ---------- Solver ----------
    clicked = st.button("🚀 Schichtplan berechnen", type="primary")
    sig = json.dumps(state, sort_keys=True)  # Ergebnis gilt nur für genau diese Eingaben
    if not clicked and st.session_state.get("solutions", (None,))[0] != sig:
        st.stop()

    m = cp_model.CpModel()
    x = {(p, s): m.NewBoolVar(f"x{p}_{s}") for p in P for s in S}

    def flag(vars_, any_=True):
        """Bool = ODER (any_) bzw. UND der Variablen."""
        b = m.NewBoolVar("")
        (m.AddMaxEquality if any_ else m.AddMinEquality)(b, vars_)
        return b

    def square(expr):
        d, q = m.NewIntVar(0, 1000, ""), m.NewIntVar(0, 10**6, "")
        m.AddMaxEquality(d, [expr, 0])
        m.AddMultiplicationEquality(q, [d, d])
        return q

    # Harte Regeln
    for s_i, s in enumerate(slots):
        m.Add(sum(x[p, s_i] for p in P) == int(s["Personen"]))
        if on["inst"]:
            m.Add(sum(people[p]["e"] * x[p, s_i] for p in P) >= int(s["Min_Punkte"]))
            m.Add(sum(x[p, s_i] for p in P if people[p]["e"]) >= 1)
    for p in P:
        m.Add(sum(x[p, s] for s in S) >= glob_min)
        for s in people[p]["block"]:
            m.Add(x[p, s] == 0)
        for a, b in overlap:
            m.Add(x[p, a] + x[p, b] <= 1)
        if people[p]["Doppelschicht"] == "Nein":  # max. 1 Schicht pro Zeitfenster
            for day in {s["day"] for s in slots}:
                m.Add(sum(x[p, s] for s in S if slots[s]["day"] == day) <= 1)

    # Stufe 1-3: zuerst niemanden über den Wunsch, dann Wunschschichten, dann Anzahl.
    # Muss jemand mehr machen, zählt der Aufbau schon in Stufe 1, sonst als letzter Entscheider.
    over, wishes, count_cost, aufbau_cost, below_w, relief = [], [], [], [], [], []
    for p in P:
        d = people[p]
        n = sum(x[p, s] for s in S)
        c = m.NewIntVar(0, d["hi"], "")
        m.Add(c <= sum(x[p, s] for s in d["wish"]))
        if on["wish"]:
            # 1 Wunsch: 15, 2: 14, 3: 12, sonst 10. Zwei fremde Wünsche (20) wiegen immer noch mehr
            wishes.append({1: 15, 2: 14, 3: 12}.get(len(d["wish"]) if on["few"] else 0, 10) * c)
        if on["count"]:
            above, below = square(n - d["hi"]), square(d["hi"] - n)
            over.append((1 + d["aufbau"]) * above)  # wer aufgebaut hat, muss zuletzt ran
            count_cost.append(below)
            # Entlastung: jede Schicht unter dem Wunsch hat einen "Preis", billigste zuerst
            steps = []
            for k in range(1, d["hi"] - glob_min + 1):
                in_range = d["hi"] - k >= d["lo"]
                if in_range:    # innerhalb der Range: mit Aufbau zuerst
                    cost = 10 + k if d["aufbau"] else 28 + k
                elif k == 1:    # eine Schicht unter Wunschzahl: mit Aufbau vor ohne
                    cost = 20 if d["aufbau"] else 30
                else:           # noch weniger: erst wenn alle anderen dran waren
                    cost = 40 + 10 * k
                step = m.NewBoolVar("")
                steps.append(step)
                relief.append((cost - min(d["aufbau"], 4)) * step)
            m.Add(sum(steps) >= d["hi"] - n)
        else:
            below_w.append(square(n))
            count_cost.append(square(n))
        if on["wish"]:
            aufbau_cost.append(-d["aufbau"] * c)

    # Stufe 3: Erfahrungsmischung und Reparatur laut Checkbox
    mix, marked = [], []
    for s_i, s in enumerate(slots):
        if on["mix"]:
            mix.append(flag([x[p, s_i] for p in P if people[p]["e"] < 2] or [m.NewConstant(0)]))
        if on["rep_marked"] and s["Reparatur_wichtig"]:
            marked.append(flag([x[p, s_i] for p in P if people[p]["r"]] or [m.NewConstant(0)]))

    # Stufe 4: Wunschpartner und Wunsch nach Doppelschicht
    social, double = [], []
    for p in P:
        for q in people[p]["partners"] if on["partner"] else []:
            shared = [flag([x[p, s], x[q, s]], any_=False) for s in S]
            social.append(10 * flag(shared))  # erst jeden Partner einmal treffen
            social += shared                  # dann möglichst oft
        if on["double"] and people[p]["Doppelschicht"] == "Ja":
            for a in S:
                for b in S:
                    if a < b and slots[a]["day"] == slots[b]["day"] and (a, b) not in overlap:
                        double.append(flag([x[p, a], x[p, b]], any_=False))

    # Stufe 5: Reparatur-Mix in Schichten ohne Checkbox
    repair = []
    for s_i, s in enumerate(slots):
        if not s["Reparatur_wichtig"]:
            exp = [x[p, s_i] for p in P if people[p]["r"]]
            new = [x[p, s_i] for p in P if people[p]["r"] < 2]
            if exp and new:
                repair.append(flag([flag(exp), flag(new)], any_=False))

    # Erfahrung gleichmäßig auf die Schichten verteilen
    balance = [square(sum(people[p]["e"] * x[p, s_i] for p in P) - s["Min_Punkte"])
               for s_i, s in enumerate(slots)]

    tiers = [(False, over), (False, relief), (True, wishes), (False, count_cost), (False, aufbau_cost),
             (True, mix + [3 * v for v in marked]), (True, social + [10 * v for v in double]), (False, balance if on["balance"] else []),
             (True, repair if on["rep_mix"] else [])]
    if expert:  # eine gewichtete Summe statt Stufen
        balance_on, rep_on = balance if on["balance"] else [], repair if on["rep_mix"] else []
        parts = [("over", 10, over), ("wish", -1, wishes), ("count", 10, below_w), ("count", 1, relief), ("aufbau", 1, aufbau_cost),
                 ("marked", -10, marked), ("mix", -10, mix), ("partner", -1, social), ("double", -10, double),
                 ("balance", 10, balance_on), ("rep_mix", -10, rep_on)]
        tiers = [(False, [weights[k] * scale * sum(terms) for k, scale, terms in parts if terms])]

    NAMES = (["Gesamtkosten (niedriger ist besser)"] if expert else [
        "Über Wunschzahl (Strafe, niedriger)", "Entlastung (Kosten, niedriger)", "Wunschschichten (Punkte, höher)",
        "Abstand zur Wunschzahl (niedriger)", "Aufbau-Vorrang (niedriger)", "Mischung/Reparatur (Punkte, höher)",
        "Partner/Doppelschicht (Punkte, höher)", "Erfahrungsverteilung (Strafe, niedriger)", "Reparatur-Mix (Punkte, höher)"])

    def solve(model):
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = 20 if expert else 8
        result, unproven, costs, frozen = None, False, [], []
        for maximize, terms in tiers:
            goal = sum(terms)
            (model.Maximize if maximize else model.Minimize)(goal)
            status = solver.Solve(model)
            if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
                unproven = True
                break
            unproven |= status != cp_model.OPTIMAL
            result = {k: solver.Value(v) for k, v in x.items()}
            best = int(solver.ObjectiveValue()) if terms else 0
            costs.append(best)
            frozen.append((maximize, goal, best))
            if maximize:  # Stufe einfrieren
                model.Add(goal >= best)
            else:
                model.Add(goal <= best)
            model.ClearHints()
            for k, v in x.items():
                model.AddHint(v, result[k])
        return result, unproven, costs, frozen

    class Collect(cp_model.CpSolverSolutionCallback):
        def __init__(self, limit):
            super().__init__()
            self.seen, self.limit = set(), limit

        def on_solution_callback(self):
            self.seen.add(tuple(self.Value(v) for v in x.values()))
            if len(self.seen) >= self.limit:
                self.StopSearch()

    def count_plans(model, frozen, better, limit=200):
        """Anzahl Pläne mit diesen Kosten; 'better' = schon gefundene bessere Pläne."""
        for maximize, goal, best in frozen:
            if maximize:
                model.Add(goal >= best)
            else:
                model.Add(goal <= best)
        solver, found = cp_model.CpSolver(), Collect(limit)
        solver.parameters.enumerate_all_solutions = True
        solver.parameters.num_search_workers = 1
        solver.parameters.max_time_in_seconds = 5
        complete = solver.Solve(model, found) == cp_model.OPTIMAL and len(found.seen) < limit
        number = len(found.seen - better)
        return str(number) if complete else f"mindestens {number}"

    if clicked:
        original, search = m.Clone(), m.Clone()
        plans, counts = [], {}
        with st.spinner("Solver sucht bis zu drei Pläne ..."):
            for _ in range(3):
                result, unproven, costs, frozen = solve(search.Clone())
                if result is None:
                    break
                key = tuple(costs)
                if unproven:
                    number = "unbekannt (Zeitlimit)"
                else:
                    if key not in counts:
                        better = {tuple(p["result"].values()) for p in plans if tuple(p["costs"]) != key}
                        counts[key] = count_plans(original.Clone(), frozen, better)
                    number = counts[key]
                plans.append({"result": result, "unproven": unproven, "costs": costs, "number": number})
                # genau diesen Plan für die nächste Suche ausschließen
                search.AddBoolOr([x[k].Not() if v else x[k] for k, v in result.items()])
        st.session_state.solutions = (sig, plans)
    plans = st.session_state.solutions[1]

    if not plans:
        st.error("❌ Keine Lösung gefunden. Prüfe die roten Hinweise oben; sonst kollidieren "
                 "Blockschichten, Minimum, Besetzung, Punkte oder Doppelschicht = Nein in Kombination.")
        st.stop()
    st.success("✅ Alle aktiven harten Regeln eingehalten.")
    off = [OPTS[k] for k, v in on.items() if not v]
    if off:
        st.warning("Ausgeschaltet: " + ", ".join(off))

    if st.toggle("Berechnete Kosten anzeigen"):
        table_data = {"Kriterium (in Rangfolge)": NAMES + ["Pläne mit genau diesen Kosten"]}
        for i, p in enumerate(plans):
            values = [str(v) for v in p["costs"]] + ["—"] * (len(NAMES) - len(p["costs"]))
            table_data[f"Plan {i + 1}"] = values + [p["number"]]
        st.dataframe(pd.DataFrame(table_data), hide_index=True)

    for i, (tab, sol) in enumerate(zip(st.tabs([f"Plan {i + 1}" for i in range(len(plans))]), plans)):
        with tab:
            result = sol["result"]
            if sol["unproven"]:
                st.info("Zeitlimit erreicht: gültiger Plan, aber eventuell nicht optimal.")
            if i:
                changed = sum(any(result[p, s] != plans[0]["result"][p, s] for p in P) for s in S)
                st.caption(f"{changed} Schicht(en) anders besetzt als in Plan 1.")
            who = [[p for p in P if result[p, s]] for s in S]
            plan = pd.DataFrame([{
                "Schicht": s["Schicht"],
                "Personen": ", ".join(names[p] for p in who[i]),
                "Installation": ", ".join(f"{k}× {l}" for j, l in enumerate(INST)
                                      if (k := sum(people[p]["e"] == j for p in who[i]))),
                "Mischung": "✅" if any(people[p]["e"] < 2 for p in who[i]) else "⚠️ nur alte Hasen",
                "Reparatur": ("✅" if any(people[p]["r"] for p in who[i]) else "❌ fehlt")
                             if s["Reparatur_wichtig"] else "—"} for i, s in enumerate(slots)])
            st.subheader("📋 Schichtplan")
            st.dataframe(plan, hide_index=True)

            rows = []
            for p in P:
                d, mine = people[p], {s for s in S if result[p, s]}
                n = len(mine)
                met = [(names[q], sum(result[q, s] for s in mine)) for q in d["partners"]]
                missed = d["wish"] - mine
                rows.append({
                    "Name": d["name"],
                    "Anzahl": f"{'✅' if d['lo'] <= n <= d['hi'] else '⚠️'} {n} (Wunsch {d['lo']}{'–' + str(d['hi']) if d['hi'] > d['lo'] else ''})",
                    "Wunschschichten": "—" if not d["wish"] else f"{len(d['wish'] & mine)}/{len(d['wish'])}"
                        + (" ✅" if n and len(d["wish"] & mine) >= min(n, len(d["wish"]))
                           else " ❌ offen: " + ", ".join(labels[s] for s in sorted(missed))),
                    "Wunschpartner": ", ".join(f"{who_} ✅ {k}x" if k else f"{who_} ❌" for who_, k in met) or "—",
                    "Blockschichten": "✅" if d["block"] else "—",
                    "Doppelschicht": "❌ nicht erfüllt" if d["Doppelschicht"] == "Ja"
                        and len({slots[s]["day"] for s in mine}) == n else "✅"})
            st.subheader("🔍 Wunsch-Check")
            st.dataframe(pd.DataFrame(rows), hide_index=True)

            st.download_button("📥 CSV herunterladen", plan.to_csv(index=False).encode("utf-8-sig"),
                               f"Schichtplan_{i + 1}.csv", "text/csv", key=f"csv_{i}")
