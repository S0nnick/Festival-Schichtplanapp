import datetime
import pandas as pd
from ortools.sat.python import cp_model
import streamlit as st


def normalize_text(text):
    """Macht Text-Eingaben unempfindlich gegenüber Groß-/Kleinschreibung, Punkten und Leerzeichen."""
    if not text or pd.isna(text):
        return ""
    return str(text).lower().replace(".", "").replace(" ", "").strip()


# ---------------------------------------------------------
# 0. SEITEN INITIALISIERUNG & SESSION STATE
# ---------------------------------------------------------
st.set_page_config(page_title="Festival Schichtplaner", layout="wide")
st.title("🎪 xstage Festival Schichtplaner")
st.caption(
    "Eingabe von Schichtsperren, Wunschschichten und Wunschpartnern (alle Wünsche sind optional)."
)

INITIAL_DATA = pd.DataFrame([
    {
        "Name": "Niklas",
        "Erfahren": True,
        "Kann_Erklaeren": True,
        "Aufbau_Tage": 0,
        "Sperrschicht_1": "Do. Früh",
        "Sperrschicht_2": "Sa spät",
        "Wunschschicht": "fr spät",
        "Wunschpartner": "Tim",
        "Doppelschicht": "Nein",
    },
    {
        "Name": "Martin",
        "Erfahren": True,
        "Kann_Erklaeren": True,
        "Aufbau_Tage": 0,
        "Sperrschicht_1": "frfrüh",
        "Sperrschicht_2": "so. spät",
        "Wunschschicht": "Do Spät",
        "Wunschpartner": "pina",
        "Doppelschicht": "Ja",
    },
    {
        "Name": "Pina",
        "Erfahren": True,
        "Kann_Erklaeren": False,
        "Aufbau_Tage": 0,
        "Sperrschicht_1": "",
        "Sperrschicht_2": "",
        "Wunschschicht": "",
        "Wunschpartner": "",
        "Doppelschicht": "Egal",
    },
    {
        "Name": "Tim",
        "Erfahren": True,
        "Kann_Erklaeren": True,
        "Aufbau_Tage": 0,
        "Sperrschicht_1": "",
        "Sperrschicht_2": "",
        "Wunschschicht": "",
        "Wunschpartner": "",
        "Doppelschicht": "Egal",
    },
    {
        "Name": "Csongor",
        "Erfahren": True,
        "Kann_Erklaeren": True,
        "Aufbau_Tage": 0,
        "Sperrschicht_1": "",
        "Sperrschicht_2": "",
        "Wunschschicht": "",
        "Wunschpartner": "",
        "Doppelschicht": "Egal",
    },
    {
        "Name": "Leni",
        "Erfahren": True,
        "Kann_Erklaeren": True,
        "Aufbau_Tage": 0,
        "Sperrschicht_1": "",
        "Sperrschicht_2": "",
        "Wunschschicht": "",
        "Wunschpartner": "",
        "Doppelschicht": "Egal",
    },
    {
        "Name": "Philipp",
        "Erfahren": True,
        "Kann_Erklaeren": True,
        "Aufbau_Tage": 0,
        "Sperrschicht_1": "",
        "Sperrschicht_2": "",
        "Wunschschicht": "",
        "Wunschpartner": "",
        "Doppelschicht": "Egal",
    },
    {
        "Name": "Gereon",
        "Erfahren": False,
        "Kann_Erklaeren": True,
        "Aufbau_Tage": 0,
        "Sperrschicht_1": "",
        "Sperrschicht_2": "",
        "Wunschschicht": "",
        "Wunschpartner": "",
        "Doppelschicht": "Egal",
    },
    {
        "Name": "Calvin",
        "Erfahren": False,
        "Kann_Erklaeren": True,
        "Aufbau_Tage": 0,
        "Sperrschicht_1": "",
        "Sperrschicht_2": "",
        "Wunschschicht": "",
        "Wunschpartner": "",
        "Doppelschicht": "Egal",
    },
    {
        "Name": "Lotti",
        "Erfahren": False,
        "Kann_Erklaeren": False,
        "Aufbau_Tage": 0,
        "Sperrschicht_1": "",
        "Sperrschicht_2": "",
        "Wunschschicht": "",
        "Wunschpartner": "",
        "Doppelschicht": "Egal",
    },
])

if "people_df" not in st.session_state:
    st.session_state["people_df"] = INITIAL_DATA.copy()

# ---------------------------------------------------------
# 1. SIDEBAR: AUTOMATISCHE SCHICHTGENERIERUNG & EINSTELLUNGEN
# ---------------------------------------------------------
st.sidebar.header("1. Schichten automatisch generieren")

start_date = st.sidebar.date_input(
    "Startdatum (z.B. Donnerstag)", datetime.date.today()
)
num_days = st.sidebar.number_input(
    "Anzahl Schichttage", min_value=1, max_value=14, value=3
)
base_target = st.sidebar.number_input(
    "Pflicht-Schichten pro Person (Soll)", min_value=0, max_value=10, value=2
)

st.sidebar.header("2. Prioritäten / Gewichtung")
weight_fairness = st.sidebar.slider(
    "Schutz vor Zusatzschichten bei Aufbau",
    1,
    100,
    20,
    help="Höherer Wert = Personen mit vielen Aufbau-Tagen bekommen extrem unwahrscheinlich Zusatzschichten.",
)
weight_partner = st.sidebar.slider("Gewichtung Wunschpartner", 1, 100, 40)
weight_wish = st.sidebar.slider("Gewichtung Wunschschicht", 1, 100, 90)

WEEKDAYS_DE = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
shifts = []
shift_names = []
shift_id = 0

for day_offset in range(num_days):
    current_date = start_date + datetime.timedelta(days=day_offset)
    day_name = WEEKDAYS_DE[current_date.weekday()]

    st.sidebar.markdown(f"### 📅 {day_name} ({current_date.strftime('%d.%m.')})")

    for shift_type in ["Früh", "Spät"]:
        default_name = f"{day_name} {shift_type}"

        col1, col2 = st.sidebar.columns(2)
        with col1:
            s_req = st.number_input(
                f"Personen: {default_name}",
                min_value=1,
                value=4,
                key=f"sreq_{shift_id}",
            )
        with col2:
            s_exp = st.number_input(
                f"Davon erfahrene",
                min_value=0,
                max_value=int(s_req),
                value=1,
                key=f"sexp_{shift_id}",
            )

        shifts.append({
            "id": shift_id,
            "name": default_name,
            "required": s_req,
            "min_experienced": s_exp,
        })
        shift_names.append(default_name)
        shift_id += 1

# ---------------------------------------------------------
# 2. HELFER-DATEN EINLESEN / EDITIEREN
# ---------------------------------------------------------
st.header("2. Personen-Daten & Präferenzen eintragen")
st.info(
    "💡 **Name**, **Erfahrung** und **Kann_Erklaeren** sind **obligatorische Eingaben** für den Solver. Alles andere kann leer bleiben."
)

col_reset, _ = st.columns([1, 4])
with col_reset:
    if st.button("🔄 Eingaben auf Standard zurücksetzen"):
        st.session_state["people_df"] = INITIAL_DATA.copy()
        st.rerun()

df_people = st.data_editor(
    st.session_state["people_df"], num_rows="dynamic", use_container_width=True
)

# ---------------------------------------------------------
# 3. SOLVER LOGIK
# ---------------------------------------------------------
if st.button("🚀 Schichtplan jetzt berechnen", type="primary"):
    people = df_people.to_dict("records")

    if len(people) == 0:
        st.warning("Bitte tragen Sie mindestens eine Person ein.")
        st.stop()

    model = cp_model.CpModel()
    objective_terms = []
    violation_vars = []

    # Normalisierte Name-Lookups
    shift_name_to_idx = {
        normalize_text(s["name"]): i for i, s in enumerate(shifts)
    }
    name_to_idx = {
        normalize_text(p["Name"]): i
        for i, p in enumerate(people)
        if str(p.get("Name", "")).strip()
    }

    # Binäre Variablen: x[p, s] = 1, wenn Person p Schicht s macht
    x = {}
    for p_idx in range(len(people)):
        for s_idx in range(len(shifts)):
            x[(p_idx, s_idx)] = model.NewBoolVar(f"x_{p_idx}_{s_idx}")

    # =========================================================
    # HARTE BEDINGUNGEN
    # =========================================================

    # 1. Genau benötigte Personen pro Schicht einteilen
    for s_idx, s in enumerate(shifts):
        model.Add(
            sum(x[(p_idx, s_idx)] for p_idx in range(len(people)))
            == s["required"]
        )

    # 2. Mindestens min_experienced erfahrene Personen pro Schicht
    for s_idx, s in enumerate(shifts):
        min_exp = s.get("min_experienced", 1)
        model.Add(
            sum(
                x[(p_idx, s_idx)]
                for p_idx, p in enumerate(people)
                if p.get("Erfahren", False)
            )
            >= min_exp
        )

    # 3. Neulinge (Weder Erfahren noch Kann_Erklaeren) dürfen NIE ohne Mentor sein
    mentor_indices = [
        p_idx
        for p_idx, p in enumerate(people)
        if p.get("Erfahren", False) or p.get("Kann_Erklaeren", False)
    ]

    for s_idx in range(len(shifts)):
        for p_idx, p in enumerate(people):
            is_novice = not p.get("Erfahren", False) and not p.get(
                "Kann_Erklaeren", False
            )
            if is_novice:
                # Wenn Novice p eingeteilt ist, muss mind. 1 Mentor in derselben Schicht sein
                model.Add(
                    sum(
                        x[(m_idx, s_idx)]
                        for m_idx in mentor_indices
                        if m_idx != p_idx
                    )
                    >= x[(p_idx, s_idx)]
                )

    # 4. Präzise Doppelschicht Logik (Harte Bedingung bei "Nein")
    for p_idx, p in enumerate(people):
        ds_preference = str(p.get("Doppelschicht", "Egal")).strip().lower()

        for d in range(num_days):
            s_early = d * 2
            s_late = d * 2 + 1

            if s_late < len(shifts):
                if ds_preference == "nein":
                    # Harte Sperre: Max 1 Schicht an demselben Kalendertag
                    model.Add(x[(p_idx, s_early)] + x[(p_idx, s_late)] <= 1)

                elif ds_preference == "ja":
                    # Soft Bonus: Exakt wenn Früh + Spät am selben Tag gemacht werden
                    is_double = model.NewBoolVar(f"ds_{p_idx}_day_{d}")
                    model.AddBoolAnd([
                        x[(p_idx, s_early)],
                        x[(p_idx, s_late)],
                    ]).OnlyEnforceIf(is_double)
                    model.AddBoolOr([
                        x[(p_idx, s_early)].Not(),
                        x[(p_idx, s_late)].Not(),
                    ]).OnlyEnforceIf(is_double.Not())

                    objective_terms.append(-30 * is_double)

    # =========================================================
    # WEICHE BEDINGUNGEN & OPTIMIERUNG
    # =========================================================

    # A) Sperrschichten (Weich mit extrem hoher Strafe)
    for p_idx, p in enumerate(people):
        for key in ["Sperrschicht_1", "Sperrschicht_2"]:
            clean_input = normalize_text(p.get(key, ""))
            if clean_input in shift_name_to_idx:
                s_idx = shift_name_to_idx[clean_input]

                violated = model.NewBoolVar(f"viol_{p_idx}_{s_idx}_{key}")
                model.Add(x[(p_idx, s_idx)] == 1).OnlyEnforceIf(violated)
                model.Add(x[(p_idx, s_idx)] == 0).OnlyEnforceIf(violated.Not())

                objective_terms.append(violated * 100000)
                violation_vars.append({
                    "person": p["Name"],
                    "shift": shifts[s_idx]["name"],
                    "var": violated,
                })

    # B) Wunschschichten
    for p_idx, p in enumerate(people):
        clean_wish = normalize_text(p.get("Wunschschicht", ""))
        if clean_wish in shift_name_to_idx:
            s_idx = shift_name_to_idx[clean_wish]
            objective_terms.append(-weight_wish * x[(p_idx, s_idx)])

    # C) Wunschpartner
    for p_idx, p in enumerate(people):
        clean_partner = normalize_text(p.get("Wunschpartner", ""))
        if (
            clean_partner in name_to_idx
            and name_to_idx[clean_partner] != p_idx
        ):
            partner_idx = name_to_idx[clean_partner]
            for s_idx in range(len(shifts)):
                together = model.NewBoolVar(
                    f"together_{p_idx}_{partner_idx}_{s_idx}"
                )
                model.AddBoolAnd([
                    x[(p_idx, s_idx)],
                    x[(partner_idx, s_idx)],
                ]).OnlyEnforceIf(together)
                model.AddBoolOr([
                    x[(p_idx, s_idx)].Not(),
                    x[(partner_idx, s_idx)].Not(),
                ]).OnlyEnforceIf(together.Not())

                objective_terms.append(-weight_partner * together)

    # D) Erklärer- & Mentor-Boni
    for s_idx in range(len(shifts)):
        for p_idx, p in enumerate(people):
            can_explain = p.get("Kann_Erklaeren", False)
            is_exp = p.get("Erfahren", False)

            if can_explain:
                objective_terms.append(-15 * x[(p_idx, s_idx)])
            if can_explain and is_exp:
                objective_terms.append(-25 * x[(p_idx, s_idx)])

    # E) Aufbau-, Zusweisungs und Fairnesslogik (Quadratisch, verhindert Aufhäufung einzelner Personen)
    num_total_shifts = len(shifts)
    for p_idx, p in enumerate(people):
        raw_aufbau = p.get("Aufbau_Tage", 0)
        try:
            aufbau_tage = (
                float(str(raw_aufbau).replace(",", "."))
                if pd.notnull(raw_aufbau) and str(raw_aufbau).strip() != ""
                else 0.0
            )
        except ValueError:
            aufbau_tage = 0.0

        actual_shifts = sum(
            x[(p_idx, s_idx)] for s_idx in range(num_total_shifts)
        )

        under_target = model.NewIntVar(0, num_total_shifts, f"under_{p_idx}")
        over_target = model.NewIntVar(0, num_total_shifts, f"over_{p_idx}")

        model.Add(actual_shifts - base_target == over_target - under_target)

        # 1. Höchste Prio: Jeder soll zwingend das base_target (z.B. 2 Schichten) erreichen
        objective_terms.append(under_target * 50000)

        # 2. Quadratische Bestrafung für Zusatzschichten:
        # Erhöht die Kosten für jede WEITERE Zusatzschicht derselben Person exponentiell!
        over_target_sq = model.NewIntVar(
            0, num_total_shifts * num_total_shifts, f"over_sq_{p_idx}"
        )
        model.AddMultiplicationEquality(
            over_target_sq, [over_target, over_target]
        )

        extra_shift_cost = int(100 + (aufbau_tage * weight_fairness))
        objective_terms.append(over_target_sq * extra_shift_cost)

    # Zielfunktion minimieren
    model.Minimize(sum(objective_terms))

    # =========================================================
    # SOLVER AUSFÜHREN & ERGEBNIS ANZEIGEN
    # =========================================================
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 5.0
    status = solver.Solve(model)

    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        # Prüfen, ob Sperrschichten gebrochen werden mussten
        actual_violations = [
            f"⚠️ **{item['person']}** muss trotz Sperrung in **{item['shift']}** arbeiten."
            for item in violation_vars
            if solver.Value(item["var"]) == 1
        ]

        if actual_violations:
            st.warning(
                "⚠️ **Achtung: Der Schichtplan konnte nicht ohne Konflikte berechnet werden!**"
            )
            for v in actual_violations:
                st.write(f"- {v}")
        else:
            st.success("✅ Schichtplan erfolgreich und ohne Konflikte berechnet!")

        # ---------------------------------------------------------
        # 4. SCHICHTPLAN-AUSGABE
        # ---------------------------------------------------------
        st.subheader("📋 Schichtplan")
        results = []
        for s_idx, s in enumerate(shifts):
            assigned = [
                people[p_idx]["Name"]
                for p_idx in range(len(people))
                if solver.Value(x[(p_idx, s_idx)]) == 1
            ]
            results.append({
                "Schicht": s["name"],
                "Benötigt": s["required"],
                "Eingeteilte Personen": ", ".join(assigned),
            })

        res_df = pd.DataFrame(results)
        st.dataframe(res_df, use_container_width=True)

        # ---------------------------------------------------------
        # 5. EVALUATIONS-MATRIX
        # ---------------------------------------------------------
        st.subheader("🔍 Regeltreue & Wunsch-Check pro Person")

        person_eval = []
        for p_idx, p in enumerate(people):
            p_name = p.get("Name", f"Person_{p_idx}")

            assigned_s_indices = [
                s_idx
                for s_idx in range(len(shifts))
                if solver.Value(x[(p_idx, s_idx)]) == 1
            ]
            num_assigned = len(assigned_s_indices)

            # Transparente Anzeige von Soll + Zusatzschichten
            if num_assigned >= base_target:
                extra = num_assigned - base_target
                shift_info = f"{num_assigned} (Soll: {base_target}" + (
                    f", +{extra} Zusatz)" if extra > 0 else ")"
                )
            else:
                missing = base_target - num_assigned
                shift_info = f"{num_assigned} (Soll: {base_target}, ⚠️ -{missing} zu wenig)"

            # Wunschschicht
            clean_wish = normalize_text(p.get("Wunschschicht", ""))
            if clean_wish in shift_name_to_idx:
                wish_s_idx = shift_name_to_idx[clean_wish]
                wish_status = (
                    "✅ Ja" if wish_s_idx in assigned_s_indices else "❌ Nein"
                )
            else:
                wish_status = "—"

            # Wunschpartner
            clean_partner = normalize_text(p.get("Wunschpartner", ""))
            if (
                clean_partner in name_to_idx
                and name_to_idx[clean_partner] != p_idx
            ):
                partner_idx = name_to_idx[clean_partner]
                shared = any(
                    solver.Value(x[(partner_idx, s_idx)]) == 1
                    for s_idx in assigned_s_indices
                )
                partner_status = "✅ Ja" if shared else "❌ Nein"
            else:
                partner_status = "—"

            # Sperrschichten
            blocked_violations = []
            has_blocked_defined = False
            for key in ["Sperrschicht_1", "Sperrschicht_2"]:
                clean_block = normalize_text(p.get(key, ""))
                if clean_block in shift_name_to_idx:
                    has_blocked_defined = True
                    block_s_idx = shift_name_to_idx[clean_block]
                    if block_s_idx in assigned_s_indices:
                        blocked_violations.append(shifts[block_s_idx]["name"])

            if not has_blocked_defined:
                block_status = "—"
            elif len(blocked_violations) > 0:
                block_status = f"❌ Verletzung ({', '.join(blocked_violations)})"
            else:
                block_status = "✅ Eingehalten"

            person_eval.append({
                "Name": p_name,
                "Anzahl Schichten": shift_info,
                "Wunschschicht": wish_status,
                "Wunschpartner": partner_status,
                "Sperrschichten": block_status,
            })

        eval_df = pd.DataFrame(person_eval)
        st.dataframe(eval_df, use_container_width=True)

        csv = res_df.to_csv(index=False).encode("utf-8")
        st.download_button(
            "📥 Schichtplan als CSV herunterladen",
            csv,
            "Schichtplan.csv",
            "text/csv",
        )
    else:
        st.error(
            "❌ Keine gültige Zuordnung gefunden! Ursachen: Zu wenige Personen im Pool oder widersprüchliche harte Bedingungen."
        )