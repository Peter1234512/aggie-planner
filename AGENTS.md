# Rules for working on Aggie Course Planner

## Rule 1: after every change, push and deploy

The owner wants every change live. Don't wait to be asked:

1. Run the checks: `make check` (or at least `.venv/bin/python -m pytest -q` for a Python-only change). Fix anything that fails.
2. Commit in small parts, with the owner as the author.
3. Get the latest `main`, add your commits on top and push `main`. Don't open a pull request.
4. Streamlit Community Cloud redeploys https://aggie-course-planner.streamlit.app/ from `main` by itself. Open the live app and check that the change is there.

This replaces the old rule "local only, no push unless the owner asks". Never push with failing checks, and never force-push `main`. If a check can't pass, stop and tell the owner.

## Rule 2: no AI tool names on GitHub

Don't put the name of an AI tool in branch names, commit authors, commit messages, pull requests or files. Name a branch after the work, like `seat-watch-list`, and delete it when it's merged.

## Other rules that still apply

- Don't invent academic facts. Anything you can't check against the UC Davis catalog or registrar gets a `needs review` label and a source link.
- Keep each piece of academic data attached to its source and verification status. Say "confirm with an advisor" where the app can't be sure.
- Demo and sample students are made up. Never use real student records.
- RateMyProfessors: links only. Don't scrape it or copy ratings into the app; their terms forbid it. Ask the owner before showing ratings inline.
- Update `README.md` for any change a user can see.
- Keep commits small, one per change.
