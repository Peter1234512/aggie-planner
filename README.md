# Aggie Course Planner

Aggie Course Planner is a planned course scheduling and degree planning platform for UC Davis undergraduates. It will help students choose class sections for one quarter and see how those choices fit into a plan for later quarters.

## What it will do

- Generate conflict-free weekly schedules for selected courses, including required lectures, labs, and discussions.
- Rank valid options by preferences such as later start times, shorter gaps, and fewer days on campus. Show why each option ranked where it did.
- Track completed and planned coursework against a supported catalog-year checklist. Flag unmet prerequisites, missing requirements, and unconfirmed future offerings.

## How it will work

A Python solver will use recursive backtracking to rule out conflicting combinations before ranking valid schedules. A FastAPI service and SQLite will support the planner, and a Next.js interface will show weekly schedules and quarter-by-quarter plans.

**Status** · In development. The first release is planned around a small, labeled dataset. This independent project is designed for exploration. Use [Schedule Builder](https://registrar.ucdavis.edu/registration/register-for-classes/schedule-builder) for registration and [UC Davis degree planning resources](https://registrar.ucdavis.edu/registration/plan) for official requirements.
