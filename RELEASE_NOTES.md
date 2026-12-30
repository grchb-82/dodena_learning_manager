# DODENA MATHEMARCH v1.0.0

## Guardian access

- Administrators can explicitly assign guardian accounts in the integration options.
- Assigned guardians can access every learning profile, manage learning progress, grades and learning controls, and recalculate previously configured screen-time transfers.
- Learners can access only their own assigned profile. Account mappings and technical destinations remain administrator-only.

## Learning controls

- Completed learning checks remain visible in a separate history.
- Decisions, mastery observations, comments, reviewers and timestamps are retained independently of the original task lifecycle.
- Existing resolved checks that are still stored appear in the history.

## School-specific grading

- Assign learners to named schools with shared, configurable assessment rules.
- Support traditional grades from 1 to 6, decimal grades, plus/minus modifiers and points from 0 to 100.
- Use the published IHK grading key by default for point assessments; schools can define their own point boundaries and optional subject or level overrides.
- Store original assessments together with their normalized grade and applicable rule.
- Use normalized grades for weighted subject averages, trends, targets and optional grade-based planning.
- Manage the grade book, grade reports and assessment settings directly in MATHEMARCH.

## Configuration

After upgrading and restarting Home Assistant, assign active guardian user IDs under **DODENA MATHEMARCH → Configure → Guardians**. Open **MATHEMARCH → Settings** to assign each learner's school and configure its assessment system.
