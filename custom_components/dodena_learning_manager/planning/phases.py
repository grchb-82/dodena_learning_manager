"""Phase-specific sessions and conservative subject matching."""
import re

PHASES = {1:"Orientierung",2:"Erarbeitung",3:"Übung",4:"Festigung",5:"Abschluss"}
ACTIONS = {
    1: ("Prüfungsstoff und Unterlagen prüfen", "Lernstoff aufteilen und offene Fragen notieren"),
    2: ("Lernstoff erarbeiten und zusammenfassen", "Erste Übungsaufgaben bearbeiten und Lücken markieren"),
    3: ("Lernstoff ohne Unterlagen abrufen", "Übungsaufgaben lösen und Fehler verbessern"),
    4: ("Kurze Probeprüfung durchführen", "Wissenslücken gezielt schließen und sich abfragen lassen"),
    5: ("Wichtiges kurz wiederholen und Materialien einpacken",),
}
SUBJECTS = [
    (r"\b(mathematik|mathe|m)\b", "Rechenwege erklären, passende Aufgaben rechnen und Fehler prüfen."),
    (r"\b(englisch|english|französisch|franz|latein|spanisch|e|f)\b", "Vokabeln aktiv abrufen, Grammatik anwenden und kurze Texte üben."),
    (r"\b(deutsch|d)\b", "Textverständnis, Rechtschreibung oder Grammatik anhand des angekündigten Stoffs üben."),
    (r"\b(geschichte|ge)\b", "Ereignisse und Zusammenhänge aus dem Gedächtnis erklären."),
    (r"\b(biologie|bio|chemie|physik|ph)\b", "Fachbegriffe, Abläufe, Formeln oder Schaubilder anhand des Prüfungsstoffs erklären."),
    (r"\b(geografie|geographie|erdkunde)\b", "Karten und Fachbegriffe erklären, Zusammenhänge wiedergeben."),
]


def phase(days):
    if not 1 <= days <= 21:
        return None
    return 1 if days >= 15 else 2 if days >= 8 else 3 if days >= 4 else 4 if days >= 2 else 5


def instruction(exam, p, count):
    action = ACTIONS[p][count % len(ACTIONS[p])]
    hint = next((hint for pattern,hint in SUBJECTS if re.search(pattern, exam.study_subject, re.I)), "Mit den tatsächlich angekündigten Themen arbeiten; Unklarheiten notieren.")
    if p == 1:
        hint = "Prüfungsstoff anhand der Angaben der Lehrkraft klären; keine Themen erfinden."
    if p == 5:
        hint = "Keine umfangreichen neuen Themen beginnen. Freizeit und Schlaf einplanen."
    return action, hint
