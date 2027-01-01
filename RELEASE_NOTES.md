# DODENA MATHEMARCH v1.0.2

## New

- **Measured pace:** The time of a vocabulary card comes from the new sensor of DODENA phase6, measured per child and collection during the last 14 days including today. A collection without recent practice starts with 20 seconds. If the pace changes during the day, the estimated time of today's plan changes, but not its number of cards. The next plan uses the new pace for both.
- **Open vocabulary:** Open is now what MATHEMARCH has assigned for today. The recommendation of phase6, the daily limit of a collection and the learning time of the day remain the maximum. What does not fit is assigned on the following days. The overview shows both numbers.
- **Learning checks for the parent at home:** Assign a Home Assistant person to every parent number and choose the leading parent under **Settings → Signal**. The leading parent gets the message if at home, even if both are. If only the other parent is at home, that one gets it. If nobody is at home or the presence is unknown, both get it. Only the information whether a person is at home is read.
- **Clear message:** It names the child, the completed task and the two steps of the check.
- **More data for DODENA AKUDIKO:** The sensor for the planned study time names subject, pace, cards learned today and last practice of every collection, and whether the plan of the day is already made.

## Changed

- "Stichproben pro Woche" in the settings is now called "Lernkontrollen pro Woche", like the tab and the message.

## Upgrade notes

1. Install DODENA phase6 0.1.6 first. With an older version every card counts 20 seconds.
2. Restart Home Assistant and reload the sidebar in the browser.
3. Assign the persons and the leading parent. Until then all parents get the learning checks.
