# Run your own copy

There are three ways to run the planner. All three run the same app.

| Way | Good for | What you need |
| --- | --- | --- |
| Streamlit Community Cloud | Opening it from any phone or laptop | A GitHub account connected to Streamlit |
| Docker | A home server, a NAS or a small cloud machine | Docker with Compose |
| Plain Python | Trying it on your own computer | Python 3.12 or 3.13 |

Your plan is stored in your browser and in the file you save with **Save my plan**. None of these servers keep your classes or grades unless the owner adds a database. Then two things can leave a student's browser, and only if the student chooses to: their plan, by [signing in](#accounts-and-schedule-emails), and their course ratings, by turning on **Share my ratings** ([shared ratings](#shared-course-ratings)). The app never contacts RateMyProfessors: it only shows links that your browser opens when you press them.

When a student presses a professor's name, the server asks `experts.ucdavis.edu` for that professor's public profile, with no key. It sends a letter of the alphabet and the profile's ID, nothing about the student, and keeps the answer in memory for a day. If your network blocks that address, the pop-up says it couldn't reach Aggie Experts and the rest of the app works as before.

## Streamlit Community Cloud

1. Go to [share.streamlit.io](https://share.streamlit.io) and choose **Create app**.
2. Pick this repository, the branch you want to deploy, and `streamlit_app.py` as the main file.
3. Under **Advanced settings**, choose Python 3.13.
4. Choose **Deploy**. Every new commit pushed to that branch redeploys the app by itself.

### Keep it awake

Streamlit [puts an app to sleep after 12 hours without a visitor](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app). Then a visitor sees **Yes, get this app back up!** and waits about a minute.

[`visit.yml`](../.github/workflows/visit.yml) makes that rare. Every 6 hours, GitHub opens the live app in a browser, wakes it if it's asleep and checks that it shows. It's a visit and nothing else: it doesn't sign in, save or send anything. To visit now, open **Actions** on GitHub, then **Visit the live app**, then **Run workflow**.

- It can't promise the app never sleeps. GitHub can run a visit late or skip one, and Streamlit can change its rules.
- GitHub [turns the schedule off after 60 days without a change to the repository](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows). To turn it back on, open **Visit the live app** under **Actions** and choose **Enable workflow**.
- A red run means the app didn't open. Open it yourself, then look at its log on [share.streamlit.io](https://share.streamlit.io).
- Needs review: we haven't checked Streamlit's [terms](https://streamlit.io/terms-of-use) on automatic visits. If they ask you to stop, delete `visit.yml`.
- In your own copy, change the owner's name in `visit.yml` and the address in [`scripts/visit.py`](../scripts/visit.py).

An app that must never sleep needs a server that's always on, like the Docker way below on a small paid machine.

### Add a password

To add a password, open the app's **Settings**, then **Secrets**, and add

```toml
APP_PASSWORD = "pick-a-long-password"
```

To let students sign in, get their schedule by email and share how hard their classes were, see [Shared course ratings](#shared-course-ratings) for the database, then [Accounts and schedule emails](#accounts-and-schedule-emails).

## Docker

From the project folder:

```bash
docker compose up -d --build
```

Then open <http://localhost:8501>. To stop it:

```bash
docker compose down
```

To add a password, create a file named `.env` next to `compose.yaml` with

```
APP_PASSWORD=pick-a-long-password
```

and run `docker compose up -d` again. Git ignores `.env`, so the password stays off GitHub.

To update, pull the new code and rebuild:

```bash
git pull && docker compose up -d --build
```

If the build fails with `429 Too Many Requests`, Docker Hub is limiting your downloads. Build from Amazon's copy of the same Python image instead:

```bash
docker compose build --build-arg PYTHON_IMAGE=public.ecr.aws/docker/library/python:3.13-slim && docker compose up -d
```

### What the container does

- It runs as a normal user, not root, with a read-only file system and no extra Linux permissions.
- The `planner-data` volume holds the web app's saved workspaces. The Streamlit app keeps nothing there.

### Sharing it beyond your computer

`compose.yaml` lets only the computer running Docker open the app. To reach it from your phone or from the internet, put it behind a web server that adds HTTPS, and set a password. With [Caddy](https://caddyserver.com), the whole configuration is

```
planner.example.com {
    reverse_proxy 127.0.0.1:8501
}
```

Caddy gets the HTTPS certificate for you. Don't open port 8501 straight to the internet: without HTTPS, the password travels in plain text.

The password keeps strangers out of a small, personal copy. It is one shared password, not separate accounts. If several people will use your copy, Streamlit's built-in sign-in (`st.login`, with Google or another OpenID provider) is the stronger choice.

## Shared course ratings

This is optional. Without it, a student's ratings stay with their own plan, and **Course ratings** works the same. The same database also turns on [accounts](#accounts-and-schedule-emails).

With it, a student can turn on **Share my ratings**. Everyone then sees each rating on a page of its own, **Everyone's ratings** (`/everyones-ratings`), with the class and quarter but no name. Other pages show how hard a class is on average, once 5 students have rated it. It needs a Postgres database. These steps use [Neon](https://neon.com), which has a free plan:

1. Make a free account at [neon.com](https://neon.com). It doesn't ask for a credit card.
2. Create a project. Pick **AWS US West (Oregon)** as the region. You can't change it later.
3. On the project's page, choose **Connect** and copy the connection string. It starts with `postgresql://`. It holds the database's password, so don't post it anywhere or commit it.
4. On Streamlit Community Cloud, open the app's **Settings**, then **Secrets**, and add

   ```toml
   RATINGS_DATABASE_URL = "postgresql://..."
   ```

   With Docker, put `RATINGS_DATABASE_URL=postgresql://...` in `.env` instead. With plain Python, set it in your shell.
5. Open **Course ratings**. A card called **Share with other students** is there now. The app makes its table by itself.

**What is stored:** the class code, the rating, the quarter it was taken, a code made from a random ID that the student's browser keeps, and whether the student agreed to have each rating listed. No name, email, grade, major, plan or time. If the student signs in, their account keeps the random ID too, so whoever runs the database could match the two. Turning the switch off, or **Start over**, deletes that student's rows.

**What to know:**

- The app can't check that someone took a class, and a person who uses two browsers without signing in can rate twice. The app says so next to every average.
- A student who isn't signed in and clears their browser's data can't take their ratings back anymore. The app warns them.
- A new rating shows within a few seconds, even on pages that are already open. Changes made some other way, like the SQL below or a second copy of the app on the same database, take up to an hour. That lets the free database sleep in between.
- Ratings shared before **Everyone's ratings** existed aren't listed there, because those students were told that others see only averages. They still count toward averages. **Course ratings** asks each of those students, with one button to list theirs too.
- The page never says which ratings came from the same student.
- If the database can't be reached, the app says so, keeps the rating with the student's plan and tries again. The app's log has the reason.

To see what's there, run this in Neon's **SQL Editor**:

```sql
SELECT course, round(avg(score), 1) AS average, count(*) FROM shared_course_ratings GROUP BY course ORDER BY course;
```

To take out ratings that look fake for one class, change the code and run

```sql
DELETE FROM shared_course_ratings WHERE course = 'MAT 021A';
```

A browser that shared one of those sends it again only when its student changes something. To turn sharing off for everyone, remove `RATINGS_DATABASE_URL`.

To run the tests on a real Postgres, set `TEST_DATABASE_URL` to an empty test database. Its ratings table is deleted.

## Accounts and schedule emails

**Accounts** turn on by themselves once `RATINGS_DATABASE_URL` is set, with the steps in [Shared course ratings](#shared-course-ratings). A **Sign in** button shows up at the top right. The app makes its two tables, `accounts` and `reminder_emails`, by itself.

**Emails** need a [Resend](https://resend.com) account and a domain name you own. Without your own domain, Resend only delivers to the address you signed up to Resend with. You can't use `ucdavis.edu` or `streamlit.app`.

1. In Resend, open **Domains**, add your domain, and copy the DNS records it shows to the site where you bought the domain. Wait until Resend says **Verified**.
2. Open **API Keys** and make a key with **Sending access**. The app only sends. A key with **Full access** works too.
3. On Streamlit Community Cloud, open the app's **Settings**, then **Secrets**, and add

   ```toml
   RESEND_API_KEY = "re_..."
   REMINDERS_FROM = "Aggie Course Planner <schedule@your-domain.com>"
   ```

   With Docker, put the same names in `.env` without quotes. If your copy isn't at `aggie-course-planner.streamlit.app`, add `APP_URL` with its address, so the links in the emails open it.
4. Sign in with your own email and add a class to your plan. Your schedule is in your inbox within a minute. If it isn't, check your spam folder, then look for it in Resend under **Emails**. To send another, press the bell, then **Email me my schedule**.

**What is stored:** the email, the saved plan (classes and grades, and any due dates typed before that page was removed), whether we may email them, a random code for the link that stops the emails, the random ID for shared ratings, and the ID of the last email sent. Resend gets the email address and the schedule in the email.

**What to know:**

- **There's no password.** Anyone who types a student's email can open and change that student's plan. The app says so where you sign in. That was the owner's choice, to keep signing in simple.
- **Limits.** Resend's free plan sends 100 emails a day and 3,000 a month (checked December 24, 2026). Each student gets one email when they sign up, and one each time they ask for it again, up to 10 a day. When the limit runs out, the app says so, and a new student's first email is tried again the next time they open the app.
- **One email, not a series.** Nothing is scheduled for later, and no email has a deadline in it. The class times are the ones **Weekly schedule** shows, and the email says to check them in Schedule Builder.
- If the database can't be reached, changes stay in the student's browser and are saved when it's back.

To see how many accounts there are, run this in Neon's **SQL Editor**:

```sql
SELECT count(*) AS students, count(*) FILTER (WHERE reminders) AS with_emails_on FROM accounts;
```

## Plain Python

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
make app
```

Then open <http://localhost:8501>. Set `APP_PASSWORD` in your shell to try the password screen.
