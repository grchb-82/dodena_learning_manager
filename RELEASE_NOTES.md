# DODENA MATHEMARCH v1.0.1

## Fixes

- **Deadlines in the text:** Homework such as "Abgabe am 29.01.2027" or "bis Mo, 18.01." now has its deadline instead of "Ohne bestätigte Frist". Without a year the next such date counts, and a weekday has to match.
- **Next lesson:** If nothing else names a deadline, it is the next lesson of the same subject. This also works when the school calendar does not contain the assignment day any more.
- **Checking off:** Homework that is checked off in the personal To-do list disappears from the open homework within seconds, also after its deadline or without one. Late work is shown as "Verspätet erledigt" and does not count as timely. Homework without a deadline does not count in the weekly result.
- **"Erledigt" button:** It is now available for homework without an entry in the personal To-do list, too. MATHEMARCH remembers it; the school source is not changed.

## New

- **Subjects not taken:** Schools list homework for the whole class. Enter the subjects that a child does not attend, for example `ev. Religion, Ethik`, under **MATHEMARCH → Settings → Learning budget & fulfillment** or in the options of the child. Their homework and exams are ignored in planning, summaries and weekly fulfillment. Case, spaces and punctuation do not matter.
- **Time of the vocabulary:** The sensor for the planned study time names the time at which the vocabulary was read (`vocabulary_as_of`), so DODENA AKUDIKO can say how old it is.

Restart Home Assistant after the update.
