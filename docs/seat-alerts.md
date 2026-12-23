# Seat alerts: what the research found

Change 5 of [CHANGE_REQUEST_2.md](../CHANGE_REQUEST_2.md) asks for a message when a seat opens in a class you want. This page is for the owner to decide what to build. Researched on December 23, 2026. **The watch list (option A) and a plain link to Coursicle (option D) are built. No alerts are built.**

## Short answer

1. **UC Davis has a public page with open seats**, the [Class Search Tool](https://registrar-apps.ucdavis.edu/courses/search/index.cfm).
2. **We can't use it for alerts today.** The site blocks programs. Building alerts on it would mean getting around that block, so we won't.
3. **The waitlist already does the most important part.** If you're first in line and a seat opens, UC Davis signs you up by itself and emails you.
4. **Best next step:** ask the registrar for permission or a data feed. Real alerts can follow if they say yes. Until then, the watch list on **Weekly schedule** reminds students to look for themselves.

## What UC Davis already offers

From the registrar's [Waitlists](https://registrar.ucdavis.edu/registration/register-for-classes/wait-lists) and [Registration](https://registrar.ucdavis.edu/registration) pages. All of it **needs review**: the site blocked this app from opening the pages, so these facts come from search summaries.

| Question | Answer |
| --- | --- |
| What happens when a seat opens? | The first student on the waitlist is registered automatically and gets a UC Davis email. If that fails (a time conflict, for example), the system tries the second student. |
| Does every class have a waitlist? | No. Some have none, and some only have one during Pass Two. |
| Is it always automatic? | No. During Schedule Adjustment, some departments control their own classes. |
| Do waitlisted units count? | Yes, toward your unit limit: 17 in Pass One, 19 in Pass Two and 28.5 during Schedule Adjustment for undergraduates. |
| When does it end? | On the 10th day of instruction. Anyone still waiting is dropped from the list. The [catalog](https://catalog.ucdavis.edu/academic-information-policies-regulations/registration-course-load/adding-dropping-courses/) says that's also the last day to add a class in Schedule Builder (read directly). |
| Is there an alert for people who aren't on the waitlist? | We found none. |

So an alert helps most when a class has no waitlist, when the department controls it, or when you haven't joined the list.

## Where seat counts are

| Source | Has seats? | Can we use it? |
| --- | --- | --- |
| [Class Search Tool](https://registrar-apps.ucdavis.edu/courses/search/index.cfm) (public) | Yes. It has an "Open Only" choice, and the registrar says to use it [as a guide only](https://registrar.ucdavis.edu/registration/schedule/class-search) because seats change all the time. In Fall, "Open" can include reserved seats during Pass One. | **Not by a program.** See below. A person can open it any time. |
| [Schedule Builder](https://registrar.ucdavis.edu/registration/register-for-classes/schedule-builder) | Yes: Open, Reserved and Waitlist counts. | **No.** It needs a UC Davis login. The app never asks for a UC Davis password or reads pages behind the login. |
| An official data feed | We found no public one. A [CAES student API](https://studentservice.caes.ucdavis.edu/) exists, but it needs a key and deals in class rosters, which are private student records. | **No**, unless the registrar offers something else. |
| [Coursicle](https://www.coursicle.com/ucdavis/) (another company) | It has a UC Davis page with Winter 2027 classes, and says it alerts you when a class goes from Closed to Open. One search said one class is free, and a later one couldn't confirm it. Prices we saw disagree too, so check in their app. | Students can use it on their own. We can link to it, not copy it. We don't know where its seat data comes from. |
| Student-made scripts | One [public example](https://github.com/JapanPanda/Notify-Me-Schedule-Builder) needs your UC Davis login. | **No.** Never give your UC Davis password to an app or script. |

### Why not just check the public page?

We asked for it once, on December 23, 2026, as a plain, named program:

- Its crawl rules ([robots.txt](https://registrar-apps.ucdavis.edu/robots.txt)) loaded. They let general crawlers in, but turn away a list of AI crawlers.
- The search page itself answered **403, "Sorry, you have been blocked"**. The registrar's main site did the same, and its [robots.txt](https://registrar.ucdavis.edu/robots.txt) also closes `/courses/`.

The block could be broad protection, not a rule about seats. Either way, it's their decision. An alert that depends on slipping past it could stop working at any time, could get blocked for everyone, and isn't right without their permission. We found no UC Davis rule that names seat checkers, for or against.

## Your options

| | What you get | Cost | Catch |
| --- | --- | --- | --- |
| **A. Watch list (built)** | The classes and CRNs you want, saved with your plan. Links to Class Search and Schedule Builder, waitlist tips, your Plan B backups, and calendar reminders to check at times you pick. | Free. Runs in the app we have. | You do the checking. |
| **B. Ask the registrar (recommended now, takes you 5 minutes)** | Permission to check the public page politely, or a feed. | Free to ask. | They may say no or take a while. |
| **C. Real alerts (only after B says yes)** | A phone message soon after a seat opens. | Likely free at small size. | Needs a second service, upkeep and your OK on contact details. |
| **D. Link to Coursicle (built)** | Alerts today, from another company. | May cost money: check in their app. | Not ours, and we can't check how well it works for UC Davis. |

**Recommendation:** A and D are built, so B is next. Don't build C before the registrar answers.

## If the registrar says yes: how alerts would work

**Checking.** Streamlit Community Cloud can't do it: the app [goes to sleep after about 12 hours without visitors](https://discuss.streamlit.io/t/why-do-my-deployed-streamlit-apps-go-to-sleep-after-24-hours-and-how-can-i-prevent-it/123337), and nothing runs while it sleeps. Two other places could:

| | [GitHub Actions schedule](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows) | [Cloudflare Workers cron](https://developers.cloudflare.com/workers/platform/limits/) |
| --- | --- | --- |
| Cost | Free for public repositories | Free plan: 5 timers and 100,000 requests a day |
| How often | Every 5 minutes at most. Runs can be late or skipped when GitHub is busy. | As often as every minute |
| Watch out | Turns itself off after 60 days without activity in the repository. GitHub's [terms](https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features) say Actions isn't for activity unrelated to building the software, and a seat checker may count as that. | One more account to look after, and little computing time per run on the free plan |

Cloudflare looks like the better fit, because its timers are made for this and the watch list stays out of the public repository. These limits also come from search summaries, so check them again before building.

**Being polite.** Check each watched class once, however many students want it. Every 10 minutes is 144 checks a day per class. Only check while registration is open, and follow any limit the registrar sets.

**When it fails.** If a check fails, wait longer before the next one. After an hour of failures, tell students "We can't see seats right now, so check Schedule Builder". Never show an old count as if it were new.

**Telling the student.** The most private way is a phone notification through a service like [ntfy](https://docs.ntfy.sh/): no email, phone number or sign-up. The app makes a long random channel name, which works like a password, and the student follows it in the ntfy app. We'd store only that name and the CRNs, and delete them when the student presses Stop or the quarter's waitlists end. Email or text messages would mean storing contact details, so they need your approval first.

## A message you can send the registrar

Send it from your own UC Davis email. The registrar's [Class Search page](https://registrar.ucdavis.edu/registration/schedule/class-search) and its scheduling team are the places to start.

> Subject: Permission to check open seats for a student planning app
>
> Hi,
>
> I'm a UC Davis student. I made a free course planning app for students (https://aggie-course-planner.streamlit.app/). I'd like to tell students when a seat opens in a class they're watching.
>
> The public Class Search Tool shows open seats, but it blocks programs, so I haven't used it. Could you tell me:
>
> 1. Is there an official feed or API with open seats by CRN that a student project can use?
> 2. If not, may my app check the Class Search Tool for only the classes students are watching, about every 10 minutes during registration? I'd follow any limit you set.
> 3. Is there someone else I should ask?
>
> The app doesn't use student records, UC Davis logins or passwords.
>
> Thank you!

## What we need from you

Will you send the message to the registrar (option B)? We won't send it for you.

## How this was checked

- **Read directly:** the 2026–27 catalog pages on [registering](https://catalog.ucdavis.edu/academic-information-policies-regulations/registration-course-load/register-for-classes/) (it links to the Class Search Tool and Schedule Builder), [adding and dropping](https://catalog.ucdavis.edu/academic-information-policies-regulations/registration-course-load/adding-dropping-courses/) (the last day to add) and [pass times](https://catalog.ucdavis.edu/academic-information-policies-regulations/registration-course-load/registration-pass-times/) (unit limits, and when sign-up is open), and both `robots.txt` files.
- **Blocked:** the Class Search Tool and the registrar's site (403). We tried each page once and stopped.
- **From search summaries only, so needs review:** the waitlist rules, what the Class Search Tool shows, Coursicle, and the GitHub, Cloudflare, Streamlit and ntfy limits.
- **Not found:** an official seat alert, a public seat feed, or a UC Davis rule about seat checkers. Not finding one doesn't prove there isn't one, which is why asking matters.
