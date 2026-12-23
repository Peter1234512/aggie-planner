# Change request 3: skip classes you don't need, minors that fill in themselves, a Minor counter, a white app

A prompt for the next round of work on Aggie Course Planner. Give it to your coding assistant as is: "Do CHANGE_REQUEST_3.md."

## How to work

The rules in [CHANGE_REQUEST_2.md](CHANGE_REQUEST_2.md#how-to-work) and [AGENTS.md](AGENTS.md) apply here too. In short:

- Build it in the live Streamlit app, not in `web/`.
- Finish one change, then test, push, merge into `main` and check the live app before starting the next.
- Don't invent academic facts. Label anything unchecked `needs review`, with a source link.
- Plans saved before the change must still open.
- Stop and ask when a check can't pass or a decision belongs to the owner.

Suggested order, quickest first: **4, 3, 1, 2.**

The numbers below were measured on December 23, 2026 with the made-up sample student.

## 1. Check a box to skip classes you won't need

**Status: built.** Three things turned out differently. Skipping the STA 35 series also takes out the classes that need it (STA 104, 108, 137, 141A and 141B), because a class can't stay without its prerequisite. ECS 117 has no box when you switch to Computer Science: it shares credit with ECS 122A, which that major requires. And if you skip STA 35A and 35B, a Statistics or Economics minor can use STA 32 instead, so they only come back when nothing else works.

**What:** You're switching majors. Next to each class or series the new major doesn't need, there's a box: **Skip the STA 35 series**. Check it, and the app leaves those classes out of your plan.

**Today:** **Switch major** lists these classes under *You won't need these if you switch*, but you can't choose. The new plan just takes them out. For the sample student going from Data Science to Computer Science B.S., 13 planned classes aren't needed, including STA 35A and STA 35B.

**Build:**

- A checkbox for each class on that list. Classes with the same subject and number (STA 35A, 35B, 35C) share one box, with a way to open it and choose class by class.
- Boxes start empty, with a **Skip all** button. A class you don't check stays in the plan.
- Under the boxes, show what changes before anything is saved: units taken out, units you still need to reach 180, and the new graduation quarter.
- **Remember the choice.** *Remake my plan*, *Fill the gaps*, *Pick GEs* and Plan B stand-ins don't suggest a skipped class. The Graduation plan page lists skipped classes with **Put it back**.

**When a box may show:** only when the app has checked that nothing needs the class: not the new major, not your minor, and not as a prerequisite for a class you're keeping. Use the engine's own answer (`unneeded` and `only_ge` from `backend/switch.py`), never a typed-in list. The answer changes with the plan:

| Switching from Data Science to | STA 35A and 35B |
| --- | --- |
| Computer Science B.S. or an engineering major in the app | Can be skipped |
| Computer Science B.S. with a Statistics or Economics minor | Needed in the plans we tested, so no box |
| Statistics A.B. or B.S. | Needed, so no box |

**Watch out for:**

- **Classes that only count for a GE.** STA 35C is one. Say so next to the box. STA 35C needs 35B first, and 35B is planned after 35A, so keeping 35C keeps all three.
- **Classes you've already taken.** They can't be skipped. The units and grade stay.
- **Retakes.** STA 35A is a retake for the sample student. Keep today's warning: if you skip it, the old grade stays in your GPA.
- **Changing your mind.** If you later pick a major or minor that needs a skipped class, put it back and say so.
- **Majors where the app only knows the prep classes.** Show no boxes, and say to ask the department.
- Say "confirm with an advisor before you drop a class you're signed up for."

**Saving:** a new `skipped` list in the saved plan, checked in `state.import_text`.

**Done when:** a Data Science student can switch to Computer Science, check one box to skip the STA 35 series, remake the plan, and not see it come back.

## 2. A minor fills in your schedule, mixed with major classes and GEs

**Status: built.** Quarters with a minor class that also have a major class and a GE went from 14 of 73 to 75 of 90. Pairs with a quarter that has no major class went from 17 to 4, and the most minor-only classes in one quarter from 4 to 2. All 23 pairs still have every minor class and finish in the same quarter. Adding a minor to a plan you already have improved too. The full table is in [`docs/routes.md`](docs/routes.md).

**What:** Pick a minor, and every class it needs goes into your plan. Quarters with a minor class also have a major class and a GE when possible.

**Today:** the first half works. For all 23 major and minor pairs the app can plan, the plan has every class the minor needs, prep classes included. The mix doesn't work yet:

| Across the 23 pairs | Today |
| --- | --- |
| Quarters with a minor class that also have a major class and a GE | 14 of 73 |
| Pairs with at least one quarter that has no major class | 17 of 23 |
| Most minor-only classes in one quarter | 4 |

**Build:**

- Teach the planner (`backend/routes.py`) to spread classes out: one major class, one minor class and one GE together, as long as there are enough of each left.
- No more than 2 minor-only classes in a quarter, unless that's the only way to finish on time.
- **Mixing never wins over the important things.** Prerequisites, unit limits, locked classes and the graduation quarter come first. No pair may finish later than it does today.
- With no plan yet, picking a minor puts it straight into the first plan. With a plan, keep the preview and the one click to accept it, because classes can move. Undo still works.
- Each class keeps its label: Major, Minor or GE.

There won't always be enough GEs to go around, so the goal is "as many quarters as possible", not all of them.

**Done when:** all 23 pairs still have every minor class, none finishes later, and all three numbers in the table are better. Add the check to the tests and the new numbers to `docs/routes.md`.

**Not in this change:** more minors. The app has four: Computer Science, Economics, Mathematics and Statistics. The owner can name the next ones.

## 3. A Minor counter at the top, next to Major and GE

**Status: built.**

**What:** four unit counters at the top of **Graduation plan**: Major, Minor, GE and All together.

**Today:** the counter is there, but it's easy to miss. **Minor only shows after you pick one**, and the card sits below the title, the buttons and the messages.

**Build:**

- Always show all four, in that order. With no minor, the Minor spot says **No minor yet** with a **Pick a minor** link.
- Move the card right under the page title, above the buttons.
- On a phone, make it four short rows, so all four fit on the first screen with the title.
- Keep the numbers as they are: done, planned and still needed. A class that counts twice still counts once in All together.
- If your major can't have the minor you picked, say why, as the app does now.

**Done when:** you see all four counters without scrolling, on a computer and on a phone, with and without a minor.

## 4. White, like the original design

**Status: built.**

**What:** the app looks white for everyone, like the first version of the website.

**Today:** the light look already uses the original colors: white cards and white top bar on a very pale page. But the app copies your device's setting, so **on a phone or computer in dark mode it turns dark navy.** The original never did that.

**Build:**

- One theme only, the light one. Tested in a copy of the app on December 23, 2026 (Streamlit 1.68):
  - **Works:** move the light colors from `[theme.light]` and `[theme.light.sidebar]` into `[theme]` and `[theme.sidebar]`, set `base = "light"`, and delete the light and dark sections. The app stays white on a dark-mode computer, and the Light/Dark choice leaves the menu.
  - **Doesn't work:** deleting only `[theme.dark]`. Streamlit then uses its own dark theme.
- Take out dark-only code and pictures that nothing uses anymore.
- Compare each page with the original (`web/`) side by side, and fix what still differs, such as the banner: the original's goes edge to edge.
- Text must still pass the 4.5:1 contrast check.

**Owner's choice:** this removes dark mode for everyone. The page behind the cards stays the original's pale `#F6F8FB`. If you want pure white there too, change that one color.

**Done when:** the live app is white on a phone set to dark mode.

## Still open from before

The **watch list** for full classes (change 5 of CHANGE_REQUEST_2.md) is researched but not built. See [docs/seat-alerts.md](docs/seat-alerts.md).
