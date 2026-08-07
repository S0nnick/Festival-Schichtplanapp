# ⛺ Festival Schichtplaner

Ein automatisierter Schichtplan-Generator für Festivals und Vereinsevents. Die Anwendung hilft dabei, Helferinnen und Helfer optimal auf verschiedene Schichten und Positionen zu verteilen, sodass alle Anforderungen abgedeckt sind.

---

## 🚀 Schnellstart & Download für Windows

Du benötigst **keine** Python-Kenntnisse oder Programmierkenntnisse, um die App zu nutzen!

### 1. Download
Klicke auf den folgenden Button, um die neueste Version für Windows herunterzuladen:

[![Download Windows Release](https://img.shields.io/badge/Download-Windows_v1.0.0-blue?style=for-the-badge&logo=windows)](https://github.com/S0nnick/Festival-Schichtplanapp/releases/latest)

*(Alternativ findest du die Datei rechts auf der GitHub-Seite unter **Releases**).*

---

### 2. Installation & Ausführen

1. **Datei herunterladen:** Lade die Datei `Festival-Schichtplaner-Windows.zip` herunter.
2. **ZIP-Datei entpacken (Wichtig!):**
   * Mache einen **Rechtsklick** auf die heruntergeladene ZIP-Datei.
   * Wähle **"Alle extrahieren..."** und klicke auf **Entpacken**.
   * *Hinweis: Die App funktioniert nicht korrekt, wenn du sie direkt innerhalb des ZIP-Ordners startest.*
3. **App starten:**
   * Öffne den entpackten Ordner `run`.
   * Mache einen Doppelklick auf die Datei **`run.exe`**.
   * Die Anwendung öffnet sich automatisch in deinem Webbrowser.

---

## 🛠️ Für Entwickler (Aus Quellcode ausführen)

Um Konflikte mit anderen Python-Projekten zu vermeiden, empfiehlt es sich, das Projekt in einer **eigenen virtuellen Umgebung** auszuführen.

### 1. Repository klonen
git clone https://github.com/S0nnick/Festival-Schichtplanapp.git
cd Festival-Schichtplanapp

---

### 2. Umgebung erstellen & aktivieren

Wähle die Option, die zu deiner Python-Installation passt:

#### Option A: Standard Python (venv)
* **Windows (CMD / PowerShell):**
  python -m venv venv
  venv\Scripts\activate

* **Linux / macOS / Git Bash:**
  python3 -m venv venv
  source venv/bin/activate

#### Option B: Anaconda / Miniconda (conda)
Führe folgende Befehle in der **Anaconda Prompt** aus:
conda create --name schichtplan_env python=3.10 -y
conda activate schichtplan_env

---

### 3. Abhängigkeiten installieren
pip install -r requirements.txt

### 4. App starten
streamlit run schichtplaner.py