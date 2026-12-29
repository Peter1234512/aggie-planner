# Aggie Course Planner

<p align="center">
  <a href="https://aggie-course-planner.streamlit.app/video">
    <picture>
      <source media="(prefers-reduced-motion: reduce)" srcset="docs/promo/still.jpg" />
      <img src="docs/promo/preview.webp" width="800" alt="Class cards fall like dominoes: an F in STA 035A knocks over seven later classes, up to a graduation card for Spring 2030. Remake my plan stands them back up. Press to watch the video." />
    </picture>
  </a>
  <br />
  <a href="https://aggie-course-planner.streamlit.app/video"><b>Watch the video</b></a> (43 seconds, with sound), or <a href="static/promo/video.mp4?raw=true">download it</a>. The student in it is made up.
</p>

<img align="right" src="web/public/books.png" width="190" alt="Illustrated stack of books and notes" />

Plan your UC Davis classes all the way to graduation. It was built for a Data Science B.S. student and works for any major.

**Open the app: [aggie-course-planner.streamlit.app](https://aggie-course-planner.streamlit.app/)**. Nothing to install; it works on a phone or laptop. If it says it went to sleep, press **Yes, get this app back up!** and give it about a minute.

Not sure where to start? Open the app and click **Try a sample student**. It shows a made-up Data Science student who failed one class.

## What it does

| Page | What you can do there |
| --- | --- |
| **Home** | Start by picking your major and saying whether you might switch. Then see your GPA, your units, whether you finish on time, and what to do next. Click **Add AP exam credit** on the first screen to enter your AP scores. When a quarter is over, it reminds you to add your grades. |
| **My grades** | Add the classes you took and your AP exam credit. If you failed one, see how a retake changes your GPA. To remove a class, check the box at the start of its row and press the trash can above the table. Find out what grades you need to reach a goal GPA. |
| **Switch major** | Decide on your major first, because your plan is built from it. **I'm staying** takes one press. Or pick any other major. The first line says when you could be in it, like **You could be in Computer Science by Spring 2028**, with each step to get there, what holds the date back and what would make it sooner. Then see the classes to take first and which of your classes count. **You won't need these if you switch** gives each planned class you could drop a checkbox (**Skip the STA 35 series**), and **Switch my plan to this major** remakes your plan without them, with a preview and an undo. Compare a few majors, fastest first. Choose **A minor** to see what a minor takes and add it to your plan. |
| **Graduation plan** | See all four years at once: Fall, Winter and Spring each year (Summer only if you want it), with units each quarter and a running total toward 180. A banner says **On track** or **Not on time** and why. When it's not on time, **Graduate by Spring 2030** (your goal) lists changes that fix it, like **Take 20 units in Winter 2029**. Press one and your plan updates right away. **Your units** stays on screen while you scroll: units done and planned for your major, minor, GE and all together. GE spots say **Pick one**: press one to replace it with a class you like. Classes that keep everything covered come first. Press a class to move it to another quarter (or drag it on a computer), or lock it so it stays put. Pick 12 to 17 units a quarter. |
| **Pick GEs** | See which GE classes in your plan you can swap, and what can go in each one's place. Each class has a tag, like **Swap for anything**, and a **Swap** button. Search for a class you'd like, such as `wine` or `VEN 3`, press **Use this class**, and pick what it replaces. Nothing saved here leaves a gap in your plan, and one press undoes it. **Add my GEs to my plan** puts in every GE you still need. |
| **Course ratings** | Rate how hard each class you finished was, from 1 (very easy) to 5 (very hard). See your easiest and hardest. Your ratings are saved only with your plan, and they also show on **My grades** and **Look up**. If the owner [set it up](docs/self-hosting.md#shared-course-ratings), you can choose to share them without your name, and see what other students say. |
| **Everyone's ratings** | See every rating students chose to share, class by class, with the quarter they took it and no names. A new one shows up by itself within a few seconds, under **Just in**. Search for a class, or put the easiest or hardest first. It has its own address, `/everyones-ratings`. This page is there only if the owner [set up sharing](docs/self-hosting.md#shared-course-ratings). |
| **Weekly schedule** | See class times for every quarter of the school year on a calendar. Each section shows its professor with a RateMyProfessors link. **Get class times** lists every class planned for that quarter and fills in their times from one page you copy off UC Davis Class Search. The list follows your graduation plan: change the plan and it changes too, even when Weekly schedule is open in another tab. Click **Add to my calendar** to put your classes in Google, Apple or Outlook calendar. Turn on **Review blocks** to get short study sessions the day after each lecture. **Your professors** shows who teaches your classes and who else you could pick. Press a professor's name to see their title, newest papers and research grants. **Plan B** lists backups for each class in case it's full. **Watch list** keeps the full classes you still want, with calendar reminders to look for a seat. |
| **Advisor** | Under **More**. Get one sheet to bring to an advising meeting: what to ask first, the classes coming up that the app couldn't fully check, your plan by quarter and room for notes. Add your own questions. Download it to print, or copy it as text to email. |
| **Look up** | Under **More**. Any class's prerequisites and sections, or any professor. Add a class to your plan right under its prerequisites. **Professors** opens with the ones teaching your next quarter's classes. **See papers and grants** shows a professor's research. |

## Accounts and your schedule by email

Press **Sign in** at the top right and type your email. That's the whole sign-up: no password, name or form.

- **Your own plan.** Each email has its own classes, grades and GE picks, saved as you work. Sign in on any device to open them. **Sign out** clears that browser, so the next person starts with their own plan.
- **Nothing is replaced without asking.** If your account and the browser hold different plans, or you changed the plan on two devices, the app asks which one to keep.
- **Your schedule by email.** Signing up sends your course schedule to your inbox right away: every quarter you've planned, with the days and times we know. No plan yet? It's sent once you add classes.
- **Send it again.** Changed your plan? Press the bell, then **Email me my schedule**. Every email has a link that stops them. If one doesn't show up, check your spam folder.
- **What to know.** With no password, anyone who types your email can open your plan and change it. **Delete my account** under the bell deletes the saved plan.

You can use everything else without an account. The owner turns accounts and emails on: see [Accounts and schedule emails](docs/self-hosting.md#accounts-and-schedule-emails).

## Your plan stays with you

Without an account, your plan is kept in your browser on this device. Click **Save my plan** to download it as a file, and **Open a saved plan** to pick it up on another device. If the app ever can't open the plan your browser kept, it stays there until you add classes, and **Your plan → Get the plan we couldn't open** downloads a copy. The server doesn't store your classes or grades unless you sign in, and it never contacts RateMyProfessors. When you press a professor's name, it asks UC Davis' [Aggie Experts](https://experts.ucdavis.edu) about that professor and sends nothing about you. Without an account, the one thing you can choose to store is how hard your classes were: with **Share my ratings** on, we keep the class, your rating, the quarter and a random ID, never your name, grades or plan. Everyone can see each rating on **Everyone's ratings**. If you sign in, that ID is saved in your account too, so your ratings count once on all your devices. Turn it off and they're deleted. Professor links open their site only when you press them.

## Open it

**On any phone or laptop (Streamlit Community Cloud).** Go to [share.streamlit.io](https://share.streamlit.io) and choose **Create app**. Pick this repository, the branch with the app (usually `main`), and `streamlit_app.py` as the main file. Under **Advanced settings**, choose Python 3.13, then **Deploy**. Every push to that branch updates the app by itself.

**On your own computer.** You need Python 3.12 or 3.13.

```bash
python3 -m venv .venv
```

```bash
.venv/bin/pip install -r requirements.txt
```

```bash
make app
```

Then open <http://localhost:8501>.

**With Docker.** Run `docker compose up -d --build` and open <http://localhost:8501>. [Running your own copy](docs/self-hosting.md) explains Docker, adding a password and sharing a copy safely.

## Good to know

- **This is a planning aid, not the official degree audit.** Check with your advisor and [Plan Your Degree](https://registrar.ucdavis.edu/registration/plan). Register in [Schedule Builder](https://registrar.ucdavis.edu/registration/register-for-classes/schedule-builder).
- **116 of the 125 majors have full degree rules**, in all five colleges, with every track, option and specialization the catalog lists. Pick yours under **Which track?** The home page and your plan say which one it's for. [All of them, with what to confirm for each](docs/majors.md). The first eleven (Computer Science, Computer Science & Engineering, Computer Engineering, Electrical Engineering, Statistics A.B. and B.S., Data Science B.S. (Foundations track), Economics A.B., Mathematics B.S., Applied Mathematics B.S. and Psychology A.B.) were checked by hand, and eight of them have checked rules for switching in. For the other 108, the rules for changing into the major are marked *needs review*: we use the catalog's prep classes and don't know the department's minimum GPA. The last nine have no set list of classes to plan from (individual majors, two B.S./M.S. programs, and two majors that take no new students), so the app shows what the catalog says.
- **Class times are known for Fall 2026 to Spring 2027 only, mostly for MAT, EDU and (Winter 2027 only) STA classes.** STA times come from UC Davis Class Search, which doesn't list rooms, and the page says the day they were saved. For any other class, open **Get class times** on **Weekly schedule**: it gives you a list to search for on Class Search, and you copy the whole results page and paste it in. The app adds every section with its CRN, times and teacher, and fits them together. Class Search blocks apps, so the app can't do that step for you. You can also type times in from Schedule Builder. Typed times are entered with AM and PM, and the app asks if a class starts before 6am.
- **Your professors: only the ones for classes you're signing up for.** On **Weekly schedule** (and on **Look up → Professors**), each professor in the schedule you picked shows their department, your section and times, a link to the posted class list, what else they teach, and notes and grading from their class pages when we have them, with the quarter and source. **See … on RateMyProfessors** opens their ratings and difficulty. **Who else teaches this class?** lists the other professors, how many of their sections fit your week, and their links. You can type in the difficulty number you saw on RateMyProfessors (1 easy to 5 hard) for each one, and the app names the lowest for each class. Those numbers are yours: they're saved only in your plan, with the date. Section lists cover only a few departments (mostly Math, Education and Statistics), and class-page notes cover 9 professors; for other classes the card says we don't know who teaches them yet.
- **Professor and research: titles, papers and grants from Aggie Experts.** Press a professor's name on **Weekly schedule** or **Look up** to see their title, department, research areas, websites, five newest papers and five newest grants. Active grants come first and are marked **Active**, so you can spot labs with funding now. Press a UC Davis co-author's name to see their research too, and **Back** to return. It comes from [Aggie Experts](https://experts.ucdavis.edu), UC Davis' public directory of its researchers, so not every lecturer or graduate student who teaches is there. The pop-up says when there's no profile. Class lists often give only an initial or a last name. Then we look for the one person with that name in the department that teaches the class and say **Likely match, check it's them**, or let you pick when it could be a few people. Aggie Experts matches papers to people by computer, so there can be mistakes. The app keeps each answer for a day to go easy on their site, and leaves out email addresses and paper summaries ([how it works](docs/sources.md#professor-research)).
- **RateMyProfessors: links only, no ratings in the app.** Their terms forbid copying ratings, so each section's professor gets one button. **RateMyProfessors profile** opens a profile we checked by hand is the same person (name, UC Davis and department). When the class list only gives an initial, like "A. Farris", some professors get a likely match instead, like **Andrew Farris on RateMyProfessors**: it needs review, so check it's the same person. Every other name, in any subject, gets **Search RateMyProfessors**, which searches UC Davis for the name. A last name alone is never treated as a match. Check the department on their page before you trust a search result.
- **Future quarters assume you pass** and that classes are offered when expected.
- **Once a quarter starts, its planned classes count as ones you're taking now.** A new plan builds on them instead of listing them again. Add your grades on **My grades** when they post.
- **A class and its online version count once.** For most of these pairs the catalog doesn't say whether both give units, so the app counts one and tells you to ask an advisor. **Pick GEs** marks the other version as the same class, so you can't add both.
- **Math classes go in the quarters the department teaches them.** MAT 150B is taught only in Winter and MAT 150C only in Spring, so the plan puts them there. This follows the [Math department's 2026–27 list](https://www.math.ucdavis.edu/undergrad/courses/all-courses), and we assume later years match. If the order can't fit your finish quarter, the plan page says which classes make it later. A class you put or locked in another quarter stays there, and the plan page says which quarters are listed. You also see that before you move or drag a class there. Other departments' quarters aren't in the app, except ECS 32C and ECS 34.
- **Overlapping classes can earn fewer units.** For example, ECS 036A earns 2 of its 4 units after ECS 032A, and MAT 021A earns 2 after MAT 017A. The plan counts only what you'd really earn, toward 180 and toward each GE area, in the order you'd take the classes. It adds enough classes to fill both.
- **AP scores take a few clicks.** Click **Add AP exam credit**, type an exam like `calc`, and tap your score. Before you save, you see the units, the classes you can skip and any limits. AP credit doesn't count for GE areas. A good score comes off your plan, so a 4 on Calculus AB means no MAT 21A. Until UC Davis posts a score to your record, the app plans with it as *expected* and marks classes that need it as "confirm it posts first". Scores are checked against the [UC Davis AP chart](https://catalog.ucdavis.edu/academic-information-policies-regulations/academic-credit/advanced-placement-ap-examinations/). AP Precalculus is listed but marked *needs review*: it counts for nothing until someone confirms the UC Davis award. Confirm with an advisor.
- **Search finds a class however you type it.** `VEN 3`, `ven 003`, `ven3` and `winemaking` all find VEN 003 Introduction to Winemaking. Search results show the GE areas a class counts for in 2026–27. GE areas can change by quarter, so confirm with the catalog or an advisor.
- **Every search box suggests as you type, from the first letter.** Classes, GE classes, professors, majors, AP exams and quarters all use the same box. The best match comes first: an exact code, then codes that start with what you typed, then words that start with it, then words that only contain it. Matching letters are highlighted. Classes show their code, title, units and GE areas; professors show their department and classes; majors show their degree and college. Type `w27` or `winter 27` for Winter 2027. Use ↑ and ↓ to move, Enter to pick and Esc to close. If nothing matches, the box says so and suggests what to try.
- **Your schedule goes into your own calendar.** On **Weekly schedule**, click **Add to my calendar** to save a calendar file (`.ics`). On a phone, open it and add the events. In Google Calendar on a computer, use **Settings → Import & export**. Each class repeats every week from the first to the last day of instruction and skips campus holidays, in Pacific time. Quarter dates for 2026–27 come from the [registrar's calendar](https://registrar.ucdavis.edu/calendar/master) and are marked *needs review*, because this app read them through a web search: check them there. Later quarters have no dates yet, so they can't be exported.
- **Decide on your major before the plan.** Setup asks **Are you thinking of switching majors?** Say *Yes or maybe* and you go straight to **Switch major**. There you can stay in one press, or pick another major and press **Make a plan for this major**. Your first plan is then already made for it. Say *No* and you go on as usual. You can switch later too, but many planned classes would change.
- **Switching majors: check what to skip, and a new plan.** On **Switch major**, **You won't need these if you switch** lists planned classes that your current major asks for but the new one doesn't, and that no class you need waits on. Each has a checkbox, and classes that go together, like STA 35A, 35B and 35C, share one. A class you don't check stays in your plan. If a class needs one you skip, it comes out too, and the page says why. If keeping a class would make the switch later, its box says by how much. If your minor needs statistics that STA 35A doesn't cover, like MGT 140, 116 and 180 for Business, the page names those classes. A class you've finished never gets a box: its units and grade stay. Before anything is saved you see the units taken out, what's left to reach 180 and your new graduation quarter. The list says when a class is a retake (skipping it leaves the old grade in your GPA), is locked, only counts for a GE now, or repeats a class the new major requires. **Remake my plan**, **Fill the gaps**, **Pick GEs** and Plan B don't bring a skipped class back. The boxes stay on **Switch major** after you switch your plan, until you say you're in the new major, so you can clear one to bring a class back. Graduation plan also lists what you skipped with **Put it back**, and a class returns by itself, with a note, if a major or minor you pick later can't be finished without it. **Switch my plan to this major** shows a preview first: graduation quarter, when prep classes are done, and what's taken out, added and moved. The new plan keeps locked classes (and what they need), and keeps other classes that still count unless that makes you graduate later. **Undo the switch** on Graduation plan puts the old plan back, even after you close the app. This works for the 116 majors whose rules the app has; for others it can only change your major. Nothing is filed with UC Davis, so confirm with an advisor.
- **The quickest switch, with a date.** Quickest means the soonest quarter you can apply, then the soonest graduation. If those two pull apart, the page shows both and you pick. The date is an estimate marked *needs review*: the app knows when you could apply, not how long approval takes, and Data Science picks students at random. It says summer classes or 17 units a quarter would help only when the planner finds a sooner quarter that way. After **Switch my plan to this major**, the app keeps planning for the major you're still in, so **Remake my plan**, **Fill the gaps** and Plan B only use classes a student in that major can take. **Graduation plan** keeps the date at the top and marks the quarter you apply. When UC Davis approves your switch, press **I'm in the new major now**. For majors with only prep lists, the app can't give a date.
- **The next class follows what you've taken.** In each "choose" list, the plan uses classes you've finished first, then goes on with a series you've started, then picks something new: after CHE 2A and 2B, Computer Science plans CHE 2C and no physics. The class says why, like *Next after CHE 002B*. This never makes your switch or graduation later. A class that would earn no credit after one you've taken is never planned. If your major asks for one, like CHE 2A after CHE 4A, the plan leaves it out, marks that rule *check* and tells you to ask the department what counts. The BIS 2A, 2B and 2C series has ended, so if you took it, it fills BIO 2, 1 and 3 the same way. For every major the app can plan, every class on the catalog's list now counts, not just the ones the app suggests. If you've finished ECS 36A in another major, **Switch major** shows how much sooner you could apply if the department lets you into ECS 36B and 36C, as a question to ask.
- **All 120 UC Davis minors.** Type to search and pick one under **Change my goals**, or on **Switch major** choose **A minor** to see which of its classes you have, what's missing, when you'd graduate with it and the rules, each with its source. **Add this minor to my plan** shows a preview first, and **Undo the minor** puts the old plan back. Every class the minor needs goes in, prep classes and prerequisites included, next to your major classes and GEs: at most 2 minor classes in a quarter when that fits, and never a later graduation because of the mixing. If you have no plan yet, your first plan comes with the minor in it. Minor classes get their own color on **Graduation plan** and count in the on-time check, **Your units**, **Fill the gaps for me** and the **Advisor** sheet. Only one class can count for both your major and your minor, and you can't pick a minor from the department that runs your major (so no Statistics minor with Data Science). Those two rules and the 2.0 GPA come from the Math department's page for its own minor. Some minors' catalog pages give their own sharing rule, grades or GPA, so those are checked too. For the rest they're marked *needs review*, because the UC Davis pages that state them refuse automated reading: open the link and confirm with an advisor. The app also says when a class lets some students sign up first, like most MGT classes, and never plans a class before its own prerequisites. A minor with tracks lists each track by itself. When part of a minor can't be planned, like an internship whose units change or a class that has ended, the page shows that part, says to ask the department, and never calls the minor complete. When you compare majors, the app says how much of your minor still counts, whether you could keep it and whether the sharing rule changes. For majors without full rules, the app checks the minor but can't fit the classes in or tell which ones are shared.
- **Every class says what it's for.** On **Graduation plan**, each class is marked Major, Minor, GE, Writing, Retake or Free choice (it only fills units). The preview shows the same marks before you press **Use this plan**.
- **Your units: a counter for major, minor, GE and all together.** On **Graduation plan** they're in one short bar that stays on screen as you scroll, on a phone too, like *GE 13 done + 43 planned of 52*. While you pick or remake a plan, it says **With this plan** and counts the plan you're looking at. Press the bar for the details: units **still needed**, requirements that are still open even though the units are covered, and how it's all counted. **Major** counts toward the unit minimum the catalog lists for your major (the app has it for 116 majors; the rest say **No unit total yet**). **GE** counts the 52 units from the three big areas, and says which areas and skills are still open. **All together** counts toward 180. A class can count for both your major and GE, so it shows in both counters but only once in All together. Units are the app's estimate and you need the right classes too, so confirm with an advisor. **Minor** counts toward the total in its catalog page. Until you pick one it says **No minor yet**, with a **Pick a minor** button. Open **How these are counted** for the sources, the areas still open and the classes that count twice.
- **Every type of GE has a counter.** The top of **Pick GEs** checks off all 12 types of GE and says how many units are still needed for any that's open. Press **Units and classes for each type** for the full counters and the 52-unit total: units **done**, **planned** and **still needed**, about how many more classes that is, and which of your classes fill it. The line on top, like *You still need about 4 GE classes*, comes from the planner, not from adding the counters up, because one class can fill a big area and a skill, and major classes fill some too. Press a counter to see its classes. **English Composition** opens your college's list in the catalog instead. The GE counter in **Your units** links here.
- **Units per quarter is what you'd like, not a hard limit.** Setup asks **How many units would you like each quarter?** A new plan stays there when it can. If that would make you graduate after your goal, it goes over in as few places as it can, spread out, and says which quarters and why before you press **Use this plan**. The same goes for **Add my GEs to my plan**, adding a minor and switching majors. To stay at your number, pick a later graduation quarter. No plan goes over 21 units in a quarter, and the app says so when a quarter needs more than UC Davis's 17-unit Pass One.
- **Not on time? Pick a fix.** Under the **Not on time** banner on **Graduation plan**, each button is a change the planner tried, and it really ends your plan by your goal. It looks for the smallest one first: a few extra units in a quarter or two, with the classes that move and the units before and after, like *Winter 2028 gets EDU 150 (13 → 17 units)*. Others can be a class or two in summer, up to 17 units every quarter, or a new plan with up to 20 units in some quarters. One press changes the plan, and **Undo it** puts the old plan and goals back. Classes you locked never move, and ones you placed yourself move only when they're after your goal. If a locked class is what's late, the app says so and lets you unlock it. If nothing works, it offers a later goal and says to ask an advisor. A quarter with extra units is kept when you remake your plan: see or remove it under **Change my goals → Quarters with more units**. No move goes over 21 units in a quarter, which is this app's own limit. UC Davis lets you sign up for 17 units in Pass One, 19 in Pass Two and 28.5 in Schedule Adjustment ([catalog](https://catalog.ucdavis.edu/academic-information-policies-regulations/registration-course-load/registration-pass-times/)), so ask an advisor before a heavy quarter.
- **Add my GEs to my plan.** One press on **Pick GEs** puts every GE you still need into quarters with room, next to your major and minor classes (or makes the whole plan if you don't have one). You see each new class first: its quarter, what it counts for, that quarter's units before and after, and when you'd finish. Then **Use this plan**, **Cancel**, or **Undo it** after. Classes you added, moved or locked stay put, a quarter goes over the units you'd like only when that's what it takes to graduate on time, and it never finishes later than a plan made from scratch. If it can't all fit on time, the page says so and shows only the changes that fix it. When two classes are equally good, it takes the one with posted times that fit your week. Adding a class by hand shows the quarter's new unit total.
- **Swap GEs, and keep everything covered.** On **Pick GEs**, each GE in your plan has one tag. **Swap for anything** means no rule depends on it, so any class that's big enough works, and the page says how big. **Swap for something similar** means it's the only class covering something, and the page says what. **You picked this** and **Locked** are your own choices. Classes that only fill units are under **Free choice** and can be swapped too. Major, minor and writing classes that also fill a GE are under **Can't be swapped**, with what each is for. A list of 10 or more shows the first 8 and a button for the rest. The tags are worked out again after every change, because swapping one class can change the others.
  - **Nothing you save there can open a rule that was covered:** a GE type, American History & Institutions, your major, your minor, a prerequisite, upper-division units, 180 units or your finish quarter. If a class would leave a gap, the main button adds one more class that fixes it, or the page shows classes that work. **Remove** works only when everything stays covered. The bar at the top undoes the last change.
  - **Find a class** lists what matches your search. **Use this class** shows which of your classes it can replace, best one first, or adds it as an extra class in a quarter with room.
  - On **Graduation plan** you can still press **Replace anyway** after a warning, for a student whose advisor approved it.
- **What do you like?** Pick topics such as music, film, food or animals (each shows how many GE classes match), type your own words, and choose **Intro classes only** or **No prerequisites**. With [shared ratings](docs/self-hosting.md#shared-course-ratings) set up, **Easiest first** puts the classes students rate easy ahead, and the lists show how hard students say it is once 5 students rate a class. **Use what I like** swaps only the GEs the app picked, never yours, and shows every change first. It searches 744 GE classes with no prerequisites. If nothing you like can cover a rule, the old class stays and the page says why. Your likes are saved with your plan, and making, remaking or filling a plan uses them.
- **Plan B: if a class is full.** Under each quarter on **Weekly schedule**, Plan B goes class by class through the schedule you picked. **Other sections that fit your week:** sections of the same class that don't clash with your other classes or busy times, with CRNs. The same lecture with another discussion comes first, then the same professor. If no single section fits, it shows a **reshuffle** that changes as few classes as possible. **Stand-ins:** other classes that count for the same thing in your plan (or the same GE area), checked by the app: swapping one in adds no prerequisite problems and doesn't make you finish later. Retakes get no stand-in. **If you can't get in:** whether taking it next quarter still works, or what it would hold up. Classes that others wait on are listed first under **Get these first**. **Copy my Plan B** gives the list as text for your registration time. The app doesn't know which seats are open: check those in Schedule Builder. Section data covers only a few departments (mostly Math and Education), so a class counts as not offered only when its department's full schedule is posted without it. That rule, the order of backups and the checks are this app's own choices; confirm big changes with an advisor.
- **Watch list: classes you want a seat in.** Under Plan B on **Weekly schedule**, press **Watch a class** and pick any section, the sections you want, or type a CRN. For each class you see whether the section fits your week, what to try if it stays full, and links to Class Search and Schedule Builder. **Add reminders to my calendar** saves a calendar file that reminds you to look, at the times you pick, until the last day to add a class. The app can't see open seats and doesn't message you: [here's why, and what it would take](docs/seat-alerts.md). For alerts today, it links to Coursicle, another company we haven't tested. Your list is saved with your plan.
- **An advisor sheet: make the meeting count.** The **Advisor** page gathers everything the app marks *needs review* or *confirm with an advisor* for your plan, and puts the most urgent first. **Ask first:** whether your plan finishes on time (or what it's missing), any failed or unfinished class, and your own questions (up to 8, saved with your plan). **Coming up:** class checks for your next two quarters with classes, plus classes that aren't in that quarter's posted sections. Then, for reference: exam credit that hasn't posted yet, degree rules the app can't check, and later quarters. Each item keeps the app's own words and source link; nothing new is added. **Download my sheet** saves a page you open in any browser, then **Print or save as PDF**: the questions with boxes to check, your plan by quarter and lines for notes come first, and the reference part starts on a new page in smaller print. **Copy as text** is for pasting into an email or appointment note. The sheet isn't an official degree audit. Why bother: in a randomized study, CUNY's ASAP program raised three-year graduation from 22% to 40% ([MDRC, 2015](https://www.mdrc.org/work/publications/doubling-graduation-rates)). ASAP pairs advising with tutoring, career help and money for school, so a sheet alone won't do that; it helps you use the meeting well. The sample student has one question of their own already.
- **Review blocks: a little study the day after each lecture.** On **Weekly schedule**, turn on **Review blocks** under the calendar. Each class gets a short session (15, 20 or 30 minutes) the day after each lecture, at most three a week. Friday's goes later that Friday, so weekends stay free. Each block goes in the first free spot: a gap between your classes, else right after your last class, else at the time the lecture usually meets. Blocks never land on a class (10 minutes to walk), a busy time or another review, and stay between 8am and 9pm. They show as dashed outlines in the class's color. Type where you'll do them, like *Shields Library*. In each block, close your notes, write down what you remember from the last class, then check and fix it. Recalling and spreading study over days were the two study methods rated most useful in a review of ten ([Dunlosky et al., 2013](https://doi.org/10.1177/1529100612453266)), and spaced sessions beat one long one ([Cepeda et al., 2006](https://doi.org/10.1037/0033-2909.132.3.354)). The timing rules are this app's choice. **Add to my calendar** includes the blocks, every week of the quarter. Classes with no times yet get no blocks until you add their times. The sample student has review blocks on.
- **The app looks like the original planner, and it's always white.** Page titles are in a book-style serif with the UC Davis water tower drawn behind them, text is navy and blue on a pale page with white cards, and each class on the weekly calendar has its own soft color. It stays light even when your phone or computer is in dark mode, because the original has no dark mode. On a phone, the drawing is small and sits under the title, **Menu** next to the logo opens the other pages and closes once you pick one, and short notes pop up at the bottom.

To run the checks:

```bash
.venv/bin/python -m unittest discover
```

```bash
npm --prefix web test
```

## Open source

Aggie Course Planner is free to use, change and share under the [MIT License](LICENSE). [NOTICE.md](NOTICE.md) lists what belongs to others, such as UC Davis catalog text and the fonts.

**Want to help?** [Open an issue](https://github.com/Peter1234512/aggie-planner/issues) for a wrong requirement, a missing class or an idea, or send a pull request. Two things keep the app trustworthy: link the UC Davis page behind any academic fact, and never add real student records or copied ratings. Run `make check` first.

## The detailed planner

The original, detailed planner (Next.js and FastAPI) is still here, for when you need every detail: AP, IB and transfer credit, approvals, locked quarters and the full audit. It keeps its own saved draft, separate from the simple app.

Enter course attempts, grades, AP scores and posted outside credit. **Add AP exam credit** is on the first screen, on the empty **My Courses** page and next to **Add courses**. Pick exams by typing, tap a score from 1 to 5, and see the credit before you save. Scores not yet on your UC Davis record count as expected credit, and courses that rely on them show as conditional, not missing. Compare major-switch timelines, check GE and degree progress, and build a four-year plan through graduation. The plan shows each school year as a row of quarters with units and a running total toward 180, counting AP and earlier credit before the first quarter. It holds a dashed spot for each GE area: choose **Pick a class** to search GE classes for that spot. Drag a course to another quarter: if the move would break a prerequisite, the app asks first. Classes missing from a quarter's posted sections get a **?**. Quarters with nothing posted yet assume each class runs every Fall, Winter and Spring, except Math classes, ECS 032C and ECS 034, which stay in the quarters their department lists. Confirm offerings and your plan with an advisor. Send a quarter to the weekly scheduler to compare published sections and instructors where meeting data is available.

This is an **independent local planning aid** for the 2026–27 catalog. An empty personal draft opens in **My Courses**. You can browse courses and professors immediately. Save your history or select **I haven’t taken any courses yet** to start personalized planning.

Confirm degree requirements and petition eligibility with an advisor through [Plan Your Degree](https://registrar.ucdavis.edu/registration/plan). Check actual meetings, restrictions, seats and registration in [Schedule Builder](https://registrar.ucdavis.edu/registration/register-for-classes/schedule-builder).

### Run the detailed planner

For an existing checkout, keep the SQLite file and run `make run` here. The clone instructions below are for a fresh installation.

**Keep this single-user app on your own computer.** It has no accounts or authentication. Exposing either server to a network would give others access to the same draft.

Use Python 3.11 or newer, Node.js 22, npm and Make on macOS or Linux. To get started with a new copy, run

```sh
git clone https://github.com/Peter1234512/aggie-planner.git
cd aggie-planner
make setup
make run
```

Open [the personal workspace](http://127.0.0.1:3000). The first setup downloads packages. Later runs need only `make run`. The offline catalog index, rule sets, sections, fonts and artwork ship with the code. The index summarizes course references and links to the official rules. The [optional local import](docs/catalog-import.md) adds full prerequisite and credit-limit wording. No campus account or third-party key is needed. Leave ports 3000 and 8000 available. Ctrl+C stops both servers.

To run the servers separately, use two terminals in the project directory after setup.

```sh
.venv/bin/python -m uvicorn backend.api:app --host 127.0.0.1 --port 8000
```

```sh
npm --prefix web run dev
```

For a production preview, keep FastAPI running, stop the Next.js development server, run `npm --prefix web run build`, then run `npm --prefix web start`.

### Try a complete workflow

These steps use a fictional example on a fresh personal draft. To try them without changing an existing personal record, start the servers with an isolated database.

```sh
scratch="$(mktemp -d)"
AGGIE_DB="$scratch/walkthrough.sqlite3" make run
```

1. In **My Courses**, choose **Add courses**, search for `mat21a` and select MAT 021A. Record it as completed in Fall 2026 with an A− and 4 units. Choose **Save courses**. For bulk entry, set a default status and term, then select several courses before saving. Grades can be added later.
2. Open **Degree Routes**. Set Computer Science B.S. as your current major and Computer Science & Engineering B.S. as a target. Use Winter 2027 through Spring 2030 with 16 units per quarter. Choose **Generate routes**.
3. Open **Compare majors**. Expand the petition and graduation rows. MAT 021A carries over as completed credit. The other courses on a suggested route remain projections. Compare a second target such as Psychology B.S. to see how a program awaiting rule review is presented.
4. In **Route options**, select the Computer Science & Engineering target and inspect the early, balanced and shared-course suggestions. Choose **Use this route**. **My plan** shows all four years with an on-time banner and running units toward 180. Drag a course to another quarter, or select it to see its prerequisite evidence, move it or remove it. Press a dashed GE spot and search `wine` to put VEN 003 there. Lock a course or quarter, then choose **Regenerate routes**. The applied plan stays in place until you accept a replacement. Reload after **Saved locally** appears to check persistence.
5. Choose **Schedule quarter** under Winter 2027. A proposed course can lack published meetings. Use the partial-quarter action to search just the courses with known times. For a reproducible single-course comparison, keep only MAT 021B in the weekly search and choose **Generate schedules**. These weekly edits leave the degree plan intact.
6. With no blocks or instructor filters, MAT 021B has 26 eligible bundles. Compare the three top results in the calendar or list. Select an instructor to inspect linked meetings and source evidence. In **Preferences**, try **Prioritize documented grading policies**. The historical Benjamin Morris policy can change the ordering. It does not predict a future grade. Pinning Maria Trnkova leaves six bundles. Blocking Monday from 9:00 to 9:50 a.m. then rules out all six.
7. Open **Course Catalog** to inspect course prerequisites, credit limits and applicable groups. Type `v` in the search box: VEN classes come first, with the matching letters highlighted. Press ↓ and Enter to open one. **Majors & degrees** shows which entries support automatic routes. In **Professors**, type `morr` to find Benjamin Morris, or search by department or course, and filter by term or evidence. Each professor has a RateMyProfessors button: their checked profile, or a UC Davis search for the name. The same button is on every section in **My Schedule** and in a course's section list.

Use Tab and Enter to navigate. The course picker supports the arrow keys and Enter. Escape closes dialogs. On a phone, use the list view for full meeting details.

### Try a grade correction

In an isolated personal workspace, enter a Fall 2026 C− in MAT 021A and a posted 2026 AP English Language and Composition score of 4. In **Admission & requirements**, review the default first-year pathway, admission date, certifications, writing, advising and standing. Select Computer Science B.S. as the current major and Statistics B.S. as the target, using Applied Statistics. Leave the 16-unit cap, Winter 2027 start, Spring 2030 target and summers off.

The preparation-first option suggests MAT 021B, ECN 001A, ECN 001B and ECS 032A in Winter 2027. Only MAT 021B has meetings in the local snapshot. After applying the route, open **General education** and **Credit breakdown** to inspect the allocation and net credit. Use **Schedule quarter** and then **Schedule 1 timed course** to inspect its linked lecture and discussion.

| View | C− on record | After changing the grade to D+ |
| --- | --- | --- |
| Next courses | MAT 021B prerequisite met | MAT 021B blocked. A repeat of MAT 021A needs placement confirmation. |
| Preparation | Fall 2027, subject to grades | Winter 2028 with a successful repeat |
| Petition | Winter 2028, conditional | Spring 2028, conditional |
| Decision | Department and college approval pending | Same approval steps, no promised date |
| Graduation | Spring 2030 projected | Spring 2030 projected after applying the revised route |

Each applied suggestion has 12 earned units (4 UC Davis and 8 AP), 0 in progress, 168 planned and 0 additional units needed toward 180. A D+ still earns four units. The planned repeat occupies four registration units and adds zero degree units. The original plan remains editable after a grade change. Blocked courses lose their projected credit until the prerequisites are addressed. The new suggestion only replaces the original plan when accepted.

The [worked example and verification notes](docs/full-degree-checks.md) explain the assumptions and unconfirmed information.

### Drafts, upgrades and reset

Existing version 2 drafts retain attempts, grades, settings, locks, selected quarters, schedule preferences and revision numbers. New AP, transfer and exception fields start empty. Existing quarter maps can omit summers and later years. The local API supplies defaults without rewriting older drafts on read.

Drafts live in a single-user, unencrypted SQLite file, `planner.sqlite3`. To use a different file, set `AGGIE_DB` to the same writable path for every server and maintenance command. No transcript upload is needed. Keep both servers on loopback. Wait for the save indicator before refreshing. Revision checks prevent a stale tab from overwriting newer changes.

- **Personal draft** opens at [the root URL](http://127.0.0.1:3000/). Use **My draft → Reset draft** to clear it after confirmation.
- **Fictional demo** opens through **Try the demo**, **Open demo** or [the demo URL](http://127.0.0.1:3000/?workspace=demo). Jamie Lee’s sample history, quarter plan and fictional meetings are saved separately. The original Fall 2026 search checks 42 bundle choices and finds 14 valid weeks. Choose **Restore demo** to undo demo edits or **Return to my draft** to resume your personal work.
- **Existing installations** can keep their SQLite file. On the first connection, the [migration](backend/workspaces.py) creates a new table alongside the original. Personal coursework, grades, plans, preferences, blocks and revisions are retained. A personal search must be run again because the old schedule used fictional meetings. An untouched old demo leaves the personal draft empty. If the previous demo's record or schedule was edited, **Previous draft** in the draft menu opens the recovered copy separately. Check it before relying on any credit.

The following maintenance commands replace the specified workspace immediately, without a confirmation prompt. Reload a running browser afterward.

| Command | Effect |
| --- | --- |
| `make reset` | Clear only the personal draft, including goals, locks and schedule. |
| `make demo` | Restore only Jamie’s demo. Open the demo URL to use it. |

### What is covered

| Data | Coverage in this local snapshot |
| --- | --- |
| [General Catalog](docs/catalog-import.md) | 230 subject pages, 10,372 distinct codes across all levels, 5,602 numbered 001–199. The 125 degree entries include 51 A.B., 72 B.S. and two integrated B.S./M.S. programs. Three are closed or suspended. |
| [Degree routes](docs/routes.md) | How the planner reads a major's rules, and the eleven majors checked by hand in detail. |
| [Majors](docs/majors.md) | Every major the app can plan, its tracks and units, its catalog page and what to confirm. The nine it can't, and why. |
| [GE and other requirements](docs/breadth.md) | 6,290 dated course versions across 5,602 undergraduate codes. Checks include topical breadth, core literacies, writing, AHI, residence, scholarship, college rules and posted IGETC or Cal-GETC. |
| [Credit rules](docs/credits.md) | Separate UC Davis, non-UC, dual-enrollment, AP, IB and other posted credit. AP charts cover 2022–2026 exam years, with 37 chart options, two additional writing-only exams and AP Precalculus marked needs review. |
| [Sections](docs/sections.md) | 494 published CRNs covering 81 courses across Fall 2026, Winter 2027 and Spring 2027. Of these, 481 bundles covering 73 courses have complete times. Seven timed courses need manual prerequisite evidence. Section and pass restrictions can require additional clearance. No complete ECS or EEC schedules are included. Later quarters have no section records. |
| [Instructors](docs/sections.md#what-a-professor-comparison-means) | 104 instructor labels, 46 matched profile links, 47 uncertain identities (14 with a likely match to check) and 11 unverified matches. Ten evidence records cover nine instructors, including three course-specific grading policies. |

The horizon covers 24 quarters from Fall 2026 through Summer 2032. Summer is optional. Add breaks, lock individual courses or freeze a quarter, and set your maximum registration load. Later years project 2026–27 rules and flag any unconfirmed course offerings. **Finish preparation**, **Apply to switch**, **Switch decision** and **Finish degree** are separate estimates. Each major gets a **Fastest way to switch** summary, such as "Earliest you can apply: Winter 2028. Courses needed first: MAT 021B, STA 032, MAT 021C, MAT 022A. Graduation: Spring 2030 (+0 quarters)", plus the courses that count toward the major and the ones that won't. Fastest means the earliest application, then the earliest graduation, then fewer units, then fewer courses that won't count. Routes and compared majors are listed in that order. The search proves a route is fastest for its chosen courses, or says when it stopped at the search limit. See [routes](docs/routes.md). A degree date is conditional on future grades, course access, catalog rights and outstanding approvals. Consult the [evidence and counting guide](docs/sources.md) and your college before relying on it.

The app has no live seats and sends no seat alerts ([here's why](docs/seat-alerts.md)), campus login, transcript import or registration. Student reviews were not imported. Automated review summaries require a permitted feed or explicit permission. No verified same-course, same-instructor historical grade distributions with sample sizes were available. Published policies apply to their cited terms.

### Verification and data refresh

```sh
.venv/bin/python -m pip install -r requirements-import.txt
make check
make benchmark
```

The [optional import requirements](requirements-import.txt) add the HTML parser for the catalog importer and its three parser tests. Without it the application, bundled snapshot checks and remaining tests still run. Stop the Next.js development server before producing a separate build in the same checkout.

```sh
.venv/bin/python -m unittest discover -v
npm --prefix web run check
npm --prefix web test
npm --prefix web run build
.venv/bin/python benchmark.py
```

Course search follows one set of rules in [backend/find.py](backend/find.py) and [web/app/search.ts](web/app/search.ts). Every web search box is the one type-ahead in [web/app/Combobox.tsx](web/app/Combobox.tsx). Short lists (professors, majors, AP exams, quarters) rank with `ChoiceIndex` in search.ts and `Choices` in find.py, tested with the same cases in [web/tests/combobox.test.mjs](web/tests/combobox.test.mjs) and [tests/test_choices.py](tests/test_choices.py). The shared cases in [tests/fixtures/search_cases.json](tests/fixtures/search_cases.json) run against both, and both test suites walk every GE course in the dataset through search. Backend tests use temporary databases. They exercise migration, revision conflicts, demo isolation, route application and locks, petition and graduation evidence, variable units, missing grades, instructor identity, published sections, schedule conflicts and exhaustive comparisons. The walkthrough above also serves as a desktop and mobile smoke test.

The bundled data requires no refresh to start. For a new snapshot, follow the [catalog rebuild and audit](docs/catalog-import.md) and [section import instructions](docs/sections.md#rebuild-or-audit). Check changed counts, page versions and exceptions before replacing local data. Instructor links and course policies need manual rechecking.

### How the planner works

The [Next.js interface](web/app/) proxies requests to [FastAPI](backend/api.py) on loopback. SQLite stores the draft inputs and selected plan. The API recalculates results on load. The [degree evaluator](backend/degree.py) checks structured prerequisites in quarter order. The [route generator](backend/routes.py) builds representative plans around locks. It can miss a feasible alternative. Try adjusting the load, dates, grade evidence or locks when no path appears.

The [weekly solver](backend/solver.py) treats a lecture and its required components as one bundle. It rejects blocked, unknown or internally conflicting meetings and recursively tries the smallest sets of options first. On a collision, it backs up and tries another bundle. Half-open intervals allow one class to begin when another ends. Feasible schedules are scored by later starts, shorter weekly gaps and fewer campus days. Optional grading-policy priority runs before the time score. Stable bundle IDs break ties.

Read the [worked interval example, backtracking trace, complexity analysis, two exercises and measured benchmark](docs/benchmark.md). The recorded six-course fixture examined 7,422 choices and found 720 valid assignments. Both larger fixtures hit the 50,000-attempt cap. Their rankings cover only the explored candidates. A comparison with OR-Tools and broader verified planning rules remain follow-ups.

#### Local HTTP interface

[Interactive API documentation](http://127.0.0.1:8000/docs) shows the full schemas. Use `GET /api/bootstrap` for a sample draft and `GET /api/catalog` for shared data.

| Endpoint | Operation |
| --- | --- |
| `GET /api/bootstrap?workspace=personal` | Read the draft, revision, evaluation, recommendations and weekly results. Other workspace keys are `demo` and `legacy` when available. |
| `GET /api/catalog` | Read the catalog, modeled program IDs, sections, professors and coverage. Append `?demo=true` for the sample timetable. |
| `POST /api/eligibility` | Check up to 16 possible additions independently for the requested quarter. Include the plan, declared major and target for the same context as a saved draft. |
| `POST /api/routes` | Preview comparisons and route alternatives for a confirmed plan and settings without changing the draft. |
| `POST /api/evaluate` | Evaluate a plan against the CS model without saving. |
| `POST /api/gpa/whatif` | GPA if each planned course ends with a guessed grade. |
| `POST /api/ge` | GE classes for one area, classes that count twice first, plus what is still needed. |
| `POST /api/switch` | Prep classes, GPA minimums and timing for switching to one major. |
| `POST /api/year` | Weekly schedules for every quarter of one school year, with typed-in section times. |
| `POST /api/calendar` | One quarter's chosen sections as an `.ics` calendar file: weekly events through the last day of instruction, skipping holidays. 404 for a quarter without dates. |
| `POST /api/rmp` | One RateMyProfessors link for each of up to 40 names (`subject` optional): a hand-checked profile, a likely match to check, or a UC Davis search. No ratings and no network calls. |
| `POST /api/schedules` | Run an independent search with no assumed personal history. Append `?demo=true` for fictional sections. The saved-draft flow checks the supplied history and plan. |
| `PUT /api/draft?workspace=personal` | Save the complete draft and current revision. A stale revision returns HTTP 409. |
| `POST /api/reset` | Supply the target revision and a `demo` boolean. True restores the demo. False clears the personal draft. |

A weekly search accepts 1–8 unique courses, 16 blocked times at most, 150 bundles per course and eight meetings per bundle. Days run from Monday (0) to Friday (4), with integer minutes from local midnight. Preference weights run from 0 to 5. The API retains up to three options and stops after 50,000 attempted choices.

| Search status | Meaning |
| --- | --- |
| `complete` | All usable combinations were considered. Check notices for excluded unknown meetings. |
| `partial` | The attempt cap ended the search. Zero results would still be inconclusive. |
| `missing_data` | Absent or incomplete sections or an unmatched instructor filter prevent a conclusion. |
| `prerequisites` | Resolve a missing prerequisite, uncertain evidence or repeat-credit issue before scheduling. |
| `infeasible` | The known options cannot meet the selected time constraints. |
