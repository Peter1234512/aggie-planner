# Change request 5: count every GE, put them in the plan, replace them with ones you like, rate your classes

A prompt for the next round of work on Aggie Course Planner. Give it to your coding assistant as is: "Do CHANGE_REQUEST_5.md."

**The goal, as one student:** I open **Pick GEs** and see every type of GE I need, how many units I have in each, and about how many classes are left. I press one button and they go into my plan next to my major and minor classes, and I still graduate on time. I don't like some of them, so I replace them with music and film classes, and the app tells me before anything breaks. Later I rate how hard my classes were on a page called **Course ratings**.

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
- `README.md` updated for anything a user can see.
- This file updated: mark the change **Status: built** and say what turned out differently.

**Facts:** don't invent any. GE rules come from `backend/breadth.py` and the [catalog's GE page](https://catalog.ucdavis.edu/undergraduate-education/university-degree-requirements/general-education-ge-requirements/). Never type a class's GE areas in by hand.

**Order:** 1, 2, 3, 4. Change 3 uses the preview from change 2.

The results below were measured on December 24, 2026 with the made-up sample student: Data Science with a Mathematics minor, starting Winter 2027, 16 units a quarter, no summer classes, Spring 2030 goal.

## 1. A counter for every type of GE

**Status: built.** What turned out differently:

- The number on top comes from the planner's GE spots when major or minor classes are still missing, and from `breadth.suggestions` when only GEs are. For the sample student it says 8 before a plan, and 4 with the six GE spots taken out.
- "About how many more classes" on one counter divides the units still needed by 4, the size of most classes.
- The app has no place to enter a posted IGETC or Cal-GETC yet. The page is ready for one, and a test covers it.

**What:** the top of **Pick GEs** shows every type of GE, always, with what's done, planned and still needed.

**Today:** the page shows numbers only for areas that still need classes. Once an area is covered, it shrinks to a name in a sentence. The sample student sees no counts at all.

**Build:** one counter for each type, plus the total.

| Group | Type | Units needed |
| --- | --- | --- |
| Big areas (52 units together) | Arts & Humanities | 12 to 20 |
| | Science & Engineering | 12 to 20 |
| | Social Sciences | 12 to 20 |
| Skills | English composition | 8 |
| | Writing Experience | 6 |
| | Oral Skills, or more writing | 3 |
| | Visual Literacy | 3 |
| | American Cultures & History | 3 |
| | Domestic Diversity | 3 |
| | World Cultures | 3 |
| | Quantitative Literacy | 3 |
| | Scientific Literacy | 3 |

- **Each counter shows** units done, planned and still needed, about how many more classes that is, and which of the student's classes fill it. Use the class each row really counted (`counted`), not every label the class carries. ASA 1 has seven labels but fills only one big area and one skill.
- **One line on top:** "You still need about 4 GE classes," or "Every GE is covered."
- Finished types stay visible with a check mark.
- Press a counter to see classes for that type in the search below.
- Match the look of **Your units** (`planner_app/units.py`), and link the GE counter there to this page.

**Watch out for:**

- **UC Davis counts GEs in units, not classes.** Always show units, and say "about" next to a number of classes.
- **Don't add up the counters to get the number of classes.** Before a plan is made, the sample student's counters add up to 15 classes. The plan needs only 8 (6 GE spots and 2 writing classes), because one class can fill a big area and a skill at once, and major classes fill some too. Take the number from the planner's own GE spots (`slots`, or `breadth.suggestions` when there's already a plan) and the writing classes still missing.
- **English composition** is part of GE in the catalog, but `backend/ge_picker.py` leaves it out. The numbers are already in the `writing-lower` and `writing-upper` rows. Each college has its own list, so pressing this counter opens the row's source link instead of the search.
- **Transfer students** with a posted IGETC or Cal-GETC have no counters to fill. Say what covers it, as `backend/units.py` does.

**Done when:** the sample student sees all 12 types with the right numbers, before and after making a plan, and a test checks them against `breadth.evaluate`.

## 2. Put the GEs in my plan, and still graduate on time

**Status: built.** What turned out differently:

- It first keeps every class in the plan where it is, like **Fill the gaps for me**. If that would finish late, it also tries moving classes the app picked, and uses that when it's sooner. The preview says which classes move or come out. Only 1 of the 28 major and minor pairs needed it (Computer Engineering with Economics).
- Taking out GE spots can leave the plan under 180 units, so the button adds a few classes for units too. The preview marks them.
- GE spots the student hasn't picked yet stay marked **Pick one** after filling gaps. Before, they lost the mark.

**What:** an **Add my GEs to my plan** button on **Pick GEs**. It puts every GE the student still needs into quarters with room, next to their major and minor classes.

**Today:** the planner can already do this, but only from the Graduation plan page. With all six GE spots taken out of the sample plan, **Fill the gaps for me** covers every GE again and still finishes in Spring 2030. On **Pick GEs**, a student can only add classes to one quarter at a time, and nothing checks the units. Adding those six classes there makes a 40-unit Winter quarter with no warning.

**Build:**

- Use the same planner as **Fill the gaps for me** (`engine.make_routes`). Don't write a second one. If major or minor classes are missing too, plan them together, so GEs never take a spot they need.
- With no plan yet, the button makes the whole plan.
- **Preview before saving:** each new class, its quarter, what it counts for, the quarter's units before and after, and the finish quarter. Then **Use this plan** or **Cancel**, with undo after.
- Classes the student added, moved or locked stay where they are. No quarter goes over their unit limit.
- Spread GEs out: a major class, a minor class and a GE in the same quarter when possible, as the planner does now.
- **If they can't all fit on time, say so** and show only the fixes that work when the planner tries them: more units a quarter, summer classes or a later quarter.
- When a student adds classes by hand, show the quarter's new unit total first, and warn when it's over their limit.

**Watch out for:**

- **Few GEs have class times yet.** The app has posted sections for 44 GE classes in Winter 2027, and only 12 of those have no prerequisites. Added GEs show up on **Weekly schedule**, but most will have no times. When two choices are equally good, pick the one with posted times that fit. Otherwise say to check Schedule Builder. Never say a class fits the week when its times aren't posted.
- GE labels after Summer 2027 are a guess from this year's catalog. Keep the note that says so.

**Done when:** the sample student with the six GEs removed presses one button and gets a plan with every GE covered, no quarter over 16 units, and a Spring 2030 finish. For all 7 majors the app can plan, with no minor and with Mathematics, Business and Economics, adding GEs this way never finishes later than the plan the app makes from scratch.

## 3. Replace GEs with ones I like

**Status: built.** What turned out differently:

- With music and film, the sample student gets 8 of the 9 GEs as music or film classes. One class stays for American History & Institutions, and the page says so.
- The app also makes the swaps in new, remade and filled plans, right after the planner makes them. Plans made on **Switch major** or by adding a minor still start from the short list. **Use what I like** changes those with one press.
- In quarters with posted classes, likes only use classes posted for that quarter.
- When the student turns off **No prerequisites**, likes also search GE classes that need another class first, but use one only when the plan meets the prerequisite.
- A GE that no rule needs right now used to be labeled **Required** on the plan. Now it says **GE**, and a class no rule asks for says **Free choice**.

**What:** a **Replace** button on every GE in the plan, and a place to say what you like so the app picks better ones.

**Today:** **Pick GEs** only has **Remove**. The Graduation plan page has a picker for the GE spots it holds, but 3 of the sample student's 9 GE classes aren't held spots, so they don't get it. The preview only checks prerequisites, so real problems slip through:

| Replacing all six GE spots with | What breaks |
| --- | --- |
| Music classes, or film classes | American History & Institutions isn't covered, so not on time |
| Food classes | The same, and 3 units short of 180 |
| Art classes | The same, plus Writing Experience and World Cultures |
| History classes | Nothing |

The app shows no warning before any of these are saved. One swap at a time can go wrong too: 102 of the 916 we tried left the plan short of 180 units, because a smaller class replaced a 4-unit one.

**Build:**

- **Replace, on each GE.** It opens the picker the Graduation plan page uses (`slot_dialog` in `app_pages/plan.py`). Move it somewhere both pages can use it. Show classes that cover the same needs first, and still let the student search for anything.
- **Check everything before saving,** and say it in plain words: GE types that open up, American History & Institutions, units to 180, upper-division units, prerequisites, the quarter's units and the finish quarter. Offer a fix when there is one, such as "Add a 3-unit class" or "Pick a class that also counts for World Cultures." The student can still choose **Replace anyway**.
- **What do you like?** Let students pick topics (music, film, food, art, animals, history and so on) or type their own, plus **Intro classes only** and **No prerequisites**. Use the app's own search (`backend/find.py`), and show how many classes match each topic.
- **Use what I like** replaces only the GEs the app picked, never ones the student picked or locked. It previews every change at once and keeps a pick when nothing they like would cover it. Say which ones stayed and why.
- **Remember the likes.** Making, remaking and filling a plan use them too.

**Order of importance:** prerequisites, then finishing on time, then every requirement covered, then 180 units, then what the student likes.

**Watch out for:**

- **The planner picks GEs from a short list of 61 classes** (`PREFERRED` in `backend/breadth.py`), so most interests would find nothing. 744 GE classes meet the same rules: 3 to 5 units, no prerequisites and no credit limits. Search those when the student has likes, and keep the short list as the fallback.
- **American History & Institutions isn't a GE,** so the GE counters look fine without it. A GE class often covers it, which is how it gets lost.
- **`week["likes"]` is taken.** It holds schedule choices like "no gaps". Use another name, such as `ge_likes`.
- Making the sample plan takes about 0.2 seconds here. Keep it under a second with likes on.

**Done when:** the sample student picks music and film, presses one button, and gets a plan with at least four music or film classes, every requirement covered, 180 units and a Spring 2030 finish. Each broken row in the table above now warns before saving. All of it has tests.

## 4. A Course ratings page

**Status: built.** The owner said yes to Part B, with [Neon](https://neon.com) as the database. It shows once the owner adds the database's address, `RATINGS_DATABASE_URL`, to the app's secrets: see [Shared course ratings](docs/self-hosting.md#shared-course-ratings). What turned out differently:

- A class that was withdrawn from (W) or is incomplete (I) can't be rated, because it wasn't finished.
- For a class taken twice, there's still one rating. It can be rated once either try is over.
- Taking a class off **My grades** also clears its rating.
- With the new page in the menu, **Due dates** moved behind "4 more" on a 1280-pixel screen. **Course ratings** shows.
- **Part B:** the database keeps a one-way code made from the browser's random ID, not the ID itself. The saved plan file never has the ID.
- Sharing sends every rating of a finished class in the catalog. Turning it off, or **Start over**, deletes them all.
- One browser can send 60 changes in 10 minutes. Taking ratings back always works.
- Averages are read once an hour, so a new rating can take that long to show. That lets the free database sleep.
- **Difficulty** shows in a list only when a class in it has 5 ratings. **Replace** says "students say 1.8 Easy (12 ratings)" under a class instead of using a column, because it's a list, not a table.
- **Easiest first** puts classes rated easier than Medium first, then ones without enough ratings, then the rest. With no topics picked, it swaps the app's GEs for classes students rate easy.
- If the plan in a browser is lost, its shared ratings stay until the student turns sharing off. The switch still shows then.
- On a phone, the five choices wrap now, so "5 Very hard" is never out of sight.

**What:** a new page called **Course ratings**, with that as its header, where students rate how hard their classes were.

**Today:** there's no way to rate a class. The app only lets a student type in the difficulty they saw for a *professor* on RateMyProfessors. That stays separate.

### Part A: your own ratings (build now)

- A new page in the top menu, `app_pages/ratings.py`. Put it right after **Pick GEs**. The menu already hides three pages behind "3 more" on a 1280-pixel screen, so check that this one shows.
- List the classes from **My grades**, newest first. Finished classes can be rated. A class you're taking now says "Rate it when it's over."
- **Difficulty from 1 to 5, in words:** 1 Very easy, 2 Easy, 3 Medium, 4 Hard, 5 Very hard. This matches the scale used for professors. Don't use stars, because five stars reads as "great", not "hard".
- One rating for each class. It can be changed or cleared.
- Say at the top how many of your classes you've rated, and list your easiest and hardest.
- Show ratings where they help: **Look up** and **My grades**.
- **Saved only in the student's plan,** with the date, like `week["difficulty"]`. Check them in `state.import_text` and clear them with **Start over**. The sample student gets a few made-up ratings.
- `backend/ratings.py` already exists and handles RateMyProfessors links. Name the new file something else, such as `backend/course_ratings.py`.

### Part B: ratings from other students (ask the owner first)

A student's own ratings can't help them choose a class they haven't taken. For that, students have to see each other's ratings, and the app has no place to keep them. Today it promises "Nothing is stored on our server," and files saved on Streamlit Community Cloud can disappear when the app restarts. So this needs a database, and the owner has to say yes. See **The owner decides**.

Once the owner says yes:

- **Sharing is off until the student turns it on.** Store only the class code, the rating, the quarter and a random ID kept in their browser. Never store a name, email, grade, major or plan.
- One rating for each class from each browser. The student can change it or delete it, and deleting it removes it from the database.
- **Show the average and the number of ratings only after 5 students rate a class.** Before that: "Not enough ratings yet."
- Then add it to **Pick GEs** and **Replace**: a **Difficulty** column, and **Easiest first** as one more thing a student can like.
- Rate classes, not professors, and don't take written comments. Both need someone to moderate them.
- Say these are ratings from students who use the app, not from UC Davis. There's no login, so the app can't prove someone took the class. Limit how fast one browser can send ratings.
- Never add fake ratings, and never send the sample student's. Don't copy any from RateMyProfessors.
- Keep the database key in Streamlit secrets, never in git. If the database is down or not set up, Part A still works.
- Update every place that says nothing is stored: `README.md`, `docs/self-hosting.md` and `status()` in `planner_app/device.py`.

**Done when:** a student can rate a finished class on **Course ratings**, close the browser, come back and still see it. A plan saved before this change still opens. A damaged rating in a saved file gets a plain message, not a crash.

## Done means

Walk through this on the live app with the sample student, and add it as a test:

- **Pick GEs** shows all 12 types with units done, planned and needed.
- Take out all six GE spots, then press **Add my GEs to my plan**. Every GE is covered, no quarter is over 16 units, and the plan still finishes in Spring 2030.
- Pick music and film, and replace the app's GEs. American History & Institutions is still covered, and it's still on time.
- Remake the plan. The student's own picks stay.
- Rate a finished class on **Course ratings**, save the plan, open it again, and the rating is there.

Then tell the owner what's live, what still says `needs review`, and what they need to decide.

## The owner decides

Use the default and keep going. List these in your final message.

- **Shared ratings (4, Part B).** Decided: yes, with Neon. Default: don't build them yet. Before asking, compare two or three free hosted databases that work with Streamlit Community Cloud. Say what each costs, where the data is kept and what the owner has to set up. Recommend one.
- **How many ratings before an average shows.** Default: 5.
- **Rating more than difficulty,** such as hours a week or "would take again". Default: difficulty only.
