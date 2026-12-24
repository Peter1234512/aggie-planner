# Change request 6: Switch major before the plan, a counter that stays on screen, and an easier Pick GEs page

A prompt for the next round of work on Aggie Course Planner. Give it to your coding assistant as is: "Do CHANGE_REQUEST_6.md."

**The goal, as one student:** I say what my major is and whether I'm switching, and only then does the app make my graduation plan. While I look at the plan or change it, I can always see how many units I have for my major, minor, GEs and in total. On **Pick GEs**, I can tell right away which classes I'm free to swap. I swap them for ones I want, and my requirements stay fully covered the whole time.

## How to work

[AGENTS.md](AGENTS.md) comes first. If anything here disagrees with it, follow AGENTS.md.

**Ship every numbered change before starting the next.** For each one:

1. Start from the latest `main`. Other sessions work on this repo too.
2. Build it in the live Streamlit app (`streamlit_app.py`, `app_pages/`, `planner_app/`, `backend/`), not in `web/`.
3. Run `make check` and `.venv/bin/python -m pytest -q`. Fix anything that fails.
4. Commit in small pieces and push `main`, without a pull request.
5. Open https://aggie-course-planner.streamlit.app/ and check that the change is there.

**Every change also needs:**

- Unit tests, a Streamlit `AppTest` for each page you touch, and a look in the browser on a computer and a phone. Run axe and fix new issues.
- Plans saved before the change still open. Check new saved fields in `state.import_text`.
- `README.md` updated for anything a user can see, and the design rules in `docs/PLAN.md` still followed.
- This file updated: mark the change **Status: built** and say what turned out differently.

**Order:** 1, 2, 3. The first two are small. The third is the big one.

The results below were measured on December 24, 2026, after change request 5 was built. "The sample student" is the made-up one in the app: Data Science with a Mathematics minor, 16 units a quarter. "Laptop" is 1280 by 900 pixels and "phone" is 390 by 844.

## 1. Switch major comes before Graduation plan

**Status: built.** What turned out differently:

- Setup shows only the major question until a major is picked. Then it asks about switching, with the rest of the goals below. **Let's go** works once both are answered.
- The step on Home moved up from the end of the list, so Switch major is there only once.
- With no plan yet, Switch major opens a short preview, **Your first plan**, with **Use this plan** and **Compare plan styles**. The second one goes to Graduation plan to pick from the styles for the new major.
- **I'm staying in ...** also shows to a student who has a plan but said "Yes or maybe" and hasn't decided.
- **Undo the switch** goes back to still deciding, if that's where the student was.

**What:** students decide on their major first, because the plan is built from it.

**Today:**

- **Switch major** is eighth in the menu, and on a laptop it's hidden behind "4 more". **Graduation plan** is third.
- Home lists it as the very last step, after due dates.
- Setup asks for your major, but not whether you're thinking of switching. It also starts with Data Science already picked, so a student can press **Let's go** without choosing.
- Deciding late means redoing the plan. When a new Data Science student with a plan switches to Computer Science, 16 of their 45 planned classes come out. For the sample student it's 22 of 42.

**Build:**

- **Menu order:** Home, My grades, **Switch major**, **Graduation plan**, Pick GEs, Course ratings, Weekly schedule, Due dates, Advisor, Look up. We tried it: on a laptop everything through Course ratings shows, and Weekly schedule moves behind "4 more".
- **Setup on Home:** start with no major picked. Then ask **Are you thinking of switching majors?** with "No, I'm staying" and "Yes or maybe". After **Let's go**, "Yes or maybe" opens Switch major. "No" works as it does now.
- **Steps on Home:** put "Decide on your major" after "Add the classes you've already taken" and before "Make your graduation plan". It's done once the student says they're staying or picks a new major.
- **On Switch major, with no plan yet:** a clear way forward for both answers. **I'm staying in Data Science** goes to Graduation plan. For a new major, the button says **Make a plan for this major**, not "Switch my plan".
- **On Graduation plan, before the first plan:** one line above the plan styles, like "This plan is for Data Science B.S. with no minor. Thinking of switching? Do that first," with a button to Switch major.

**Watch out for:**

- **Don't force anyone.** Staying takes one press, and Graduation plan always opens.
- **Making a plan straight from Switch major already works** with no plan yet. It saves the new major and remembers the one the student is still in (`major` and `now` in the profile). Keep that.
- Save the new answer in the profile and check it in `state.check_profile`. A saved plan from before this change that already has classes counts as decided, so don't ask again.
- With no plan yet, the page says "We can make a plan for Computer Science B.S.." with two periods. Fix it.

**Done when:** a new student who says "Yes or maybe" lands on Switch major, picks Computer Science, and gets their first plan already made for it. A student who says "No" reaches their plan without opening Switch major. Tests cover both, and the README table is in the new order.

## 2. The unit counter stays on screen

**Status: built.** What turned out differently:

- The bar is 64 pixels tall on a laptop and 86 on a phone, or 98 on a phone while it says "With this plan".
- The whole bar is the button. The details open in a pop-up below it, so the plan doesn't move. **Pick a minor** and the link to Pick GEs are in there.
- On a laptop the bar also says when requirements are still open, like "2 still open". On a phone that's in the details.
- If no plan can be made with the student's goals, the bar counts the plan they have.

**What:** on **Graduation plan**, the counter for Major, Minor, GE and All together is always visible: before the plan is made, while choosing one, and after.

**Today:**

- **It scrolls away.** The counter is 360 pixels tall and sits at the top. The plan starts below it, so by the time you're looking at your classes, the counter is gone.
- **It's gone right after you make a plan.** Pressing **Use this plan** keeps the page scrolled down, so the new plan shows up without it.
- **It's hidden completely** while **Remake my plan** or **Fill the gaps for me** is open (`if not st.session_state.get("choosing")` in `app_pages/plan.py`).
- **It doesn't match what's on screen.** Before the first plan, it says 0 units planned while a full plan shows right under it.

**Build:**

- **One short bar, pinned under the menu.** For each of the four: its name, units done and planned out of the target, and a small bar. For example, "GE 13 done + 43 planned of 52". At most 64 pixels tall on a laptop and 100 on a phone.
- **Details open on a press:** units still needed, open requirements, and "How these are counted". That's everything the card shows now, so nothing is lost. The page also gets about 300 pixels shorter.
- **It shows in every state.** While the student is choosing a plan, it counts the plan on screen and says "With this plan". It changes when they pick another plan style.
- **It updates right away** when a class is moved, replaced, added, removed or undone.
- Keep the links: **Pick a minor**, and GE to **Pick GEs**.

**Watch out for:**

- **Pinning works with CSS alone.** We tried `position: sticky; top: 60px` on the `stLayoutWrapper` around the card, and it stayed put after scrolling 1,200 pixels. Pin that wrapper, not the card inside it.
- Dialogs, menus and pop-up messages go on top of the bar. Nothing you jump to with the keyboard should end up hidden behind it.
- The page stops early in two places (`st.stop()`), while choosing the first plan and while remaking one. The bar has to be drawn before both.
- Don't make a screen reader read all four numbers again after every change.
- Keep the special cases: no minor, a major without a unit total, and GE covered by IGETC.

**Done when:** the bar is visible at the top, middle and bottom of the page, on a laptop and a phone, in all of these: no plan yet, choosing a plan, right after **Use this plan**, remaking, filling gaps, and after dragging a class. Its numbers match the plan on screen each time.

## 3. Make Pick GEs easy to use

**Status: built.** What turned out differently:

- The page is 2.8 screens on a laptop (it was 4.7) and 4.9 on a phone (it was 8.3). The first laptop screen shows 4 classes you can swap. A new student can have 12 GE classes instead of 9, so a list that long shows 8 and a button for the rest.
- **Remove** is on every class, but in a full plan it nearly always opens Swap, because taking out 4 units leaves the sample plan 3 short of 180. The page says so.
- A few classes repeat credit from one the student has, like the online version of UWP 1. They don't earn all their units, so they can't take a **Swap for anything** place. The page says why.
- A class another planned class needs first goes under **Can't be swapped**. This now also counts when the catalog allows the instructor's consent instead, like MUS 3A before MUS 3B.
- A swap can put a quarter 1 unit over the student's limit, with a warning. The limit isn't in the rule for this page.
- Before the student searches, **Find a class** shows 3 suggestions. A search shows 5, with a button for more. Quarters come up when they matter: when a class is added as an extra.
- Undo covers the last change. A switch of major from before it can still be undone after that.
- The full counters and the class lists work the same for the majors the app can't plan yet.

Found and fixed on the way: 17 classes that end in "Summer Session 1 2027" crashed any page that checked them, and **Fill the gaps for me** had no way back when nothing fit.

**What:** picking GEs is one of the most important things students do here. The page should show which classes they can replace, let them put in what they want, and keep every requirement covered.

**Today,** everything needed is on the page, but it's hard to find and easy to break:

| What we checked | What happens |
| --- | --- |
| Length of the page | 4.7 screens on a laptop, 8.3 on a phone |
| First line says "Swap our picks for classes that sound fun" | The list with the **Replace** buttons is last: 3.3 screens down on a laptop, 6.2 on a phone |
| Which GEs can I replace? | It never says. In the sample plan, **any one of the 9** can be swapped for 11 of the 12 classes we tried (music, film, wine, psychology and so on) and nothing breaks. The twelfth has only 2 units |
| Why is this class here? | Each class lists every GE label it has, up to seven, so they all look required |
| Searching for a class you want | You can only **add** it. The sample plan is full at 16 units in 10 of 11 quarters, so adding goes over the limit. There's no "use this instead of" |
| **Remove** | No warning. Take out one GE and the plan drops to 177 units while the page still says "Every GE is covered." Take out five and it's 19 units short, with five GE requirements and American History & Institutions open |

**The rule for this page:** nothing saved here can open a requirement that was covered before. That means every GE type, American History & Institutions, the major, the minor, prerequisites, upper-division units, 180 units and the finish quarter.

**Build, in this order down the page:**

1. **Where you stand.** One line ("Every GE is covered. You can swap any of these 9 classes."), then the 12 GE types as a short list with check marks. The full counters open on a press. **Add my GEs to my plan** stays here when something is missing.
2. **Your GE classes,** right below, not at the bottom. Each one shows its name, quarter, units, one tag and a **Swap** button.

   | Tag | When | What the student sees |
   | --- | --- | --- |
   | **Swap for anything** | No requirement depends on it right now | "Any class with at least 3 units works." |
   | **Swap for something similar** | It's the only class covering something | "Needs to also cover World Cultures." Swap opens with those classes first |
   | **You picked this** | The student chose it | Can still be swapped |
   | **Locked** | The student locked it | Unlock it first |

   Below them, two closed sections. **Free choice** has classes that only fill units, which can be swapped too (5 in the sample plan). **Can't be swapped** has major and minor classes that also fill a GE, and says what each is for.
3. **What do you like?** Topics and **Use what I like**, as they are now.
4. **Find a class.** Replace the wide table with a simple list. Each result has **Use this class**, and the app shows which of the student's GEs it can take the place of, with the best one already picked. The student sees what changes, then saves. **Add as an extra class** is there too, but second, and only when the quarter has room.

**How a swap works:**

- Swap, pick a class, save. Before saving, the student sees a green line saying everything stays covered.
- **If the class would open a gap, offer the fix as the main button,** like "Use this class and add NAS 10 in Fall 2028". If nothing fixes it, say what's missing and show classes that do work. Take **Replace anyway** off this page.
- **Remove** works only when everything stays covered without the class. Otherwise it says why and opens Swap.
- Every change can be undone with one press.

**Watch out for:**

- **The tags change as you swap,** so work them out again after every change. In the sample plan all 9 start as "Swap for anything". After four are swapped for music, film, drama and art classes, CHI 10 is the only one left covering Writing Experience and American History & Institutions. Say on the page that swapping one class can change the others.
- **Units change too.** The sample plan has 1 unit to spare, so the first swap can be a 3-unit class like VEN 3. After that, a 4-unit class needs another 4-unit class. Work out the smallest size that fits each time.
- **Don't write a second set of rules.** `likes.covers` says what depends on a class, and `likes.check` checks a swap. For 12 search results and 9 GEs, that's 108 checks, which took 0.6 seconds here. Check only the results on screen.
- Free choice classes can start filling a GE after a swap. Keep their place in the list steady, so classes don't seem to appear from nowhere.
- Show what a class is *for* in this plan, not every label it carries.
- Keep what change request 5 added: difficulty ratings, **Easiest first**, posted times, and the note that GE labels after Summer 2027 are a guess.
- Use plain words and big enough buttons for a phone. Don't rely on color alone for the tags.

**Done when:**

- On a laptop, the first screen shows where you stand and at least two classes you can swap. On a phone, the first one is within two screens.
- The page is at most 3 screens on a laptop and 5 on a phone before anything is opened.
- A test makes a plan for each of the 7 majors the app can plan, with no minor and with Mathematics, Business and Economics. It makes 20 swaps in each through the same code the page uses, and after every swap nothing that was covered is open.
- A test takes each class tagged **Swap for anything** and tries 10 different classes in its place, each big enough and with its prerequisites met. All of them work.

## Done means

Walk through this on the live app, on a laptop and a phone, and add it as a test:

- Start as a new student. Pick Data Science, say "Yes or maybe" to switching, pick Computer Science, and make the first plan from there.
- The counter is on screen the whole time: while choosing the plan, right after making it, and at the bottom of the page.
- Open **Pick GEs**. Without scrolling far, see which classes can be swapped and why.
- Search for a music class and use it in place of a GE the app suggests. Swap four more. The tags change, and everything stays covered.
- Try to remove a class the plan needs. The page explains why and offers a swap.
- Go back to **Graduation plan**. It has your classes, and it still says every requirement is covered.

Then tell the owner what's live, what turned out differently, and what they need to decide.

## The owner decides

Use the default and keep going. List these in your final message.

- **Breaking a rule on purpose.** Default: not possible on Pick GEs. A student who has an advisor's approval can still do it on Graduation plan, which shows a warning.
- **The name "Switch major".** The page also handles minors. Default: keep the name.
- **Weekly schedule behind "4 more" on laptops.** Default: that's fine.
