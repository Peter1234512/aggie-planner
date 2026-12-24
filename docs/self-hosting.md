# Run your own copy

There are three ways to run the planner. All three run the same app.

| Way | Good for | What you need |
| --- | --- | --- |
| Streamlit Community Cloud | Opening it from any phone or laptop | A GitHub account connected to Streamlit |
| Docker | A home server, a NAS or a small cloud machine | Docker with Compose |
| Plain Python | Trying it on your own computer | Python 3.12 or 3.13 |

Your plan is stored in your browser and in the file you save with **Save my plan**. None of these servers keep your classes or grades. The one thing that can leave your browser is a course rating, and only if the owner [set up shared ratings](#shared-course-ratings) and the student turned on **Share my ratings**. The app never contacts RateMyProfessors: it only shows links that your browser opens when you press them.

## Streamlit Community Cloud

1. Go to [share.streamlit.io](https://share.streamlit.io) and choose **Create app**.
2. Pick this repository, the branch you want to deploy, and `streamlit_app.py` as the main file.
3. Under **Advanced settings**, choose Python 3.13.
4. Choose **Deploy**. Every new commit pushed to that branch redeploys the app by itself.

To add a password, open the app's **Settings**, then **Secrets**, and add

```toml
APP_PASSWORD = "pick-a-long-password"
```

To let students share how hard their classes were, see [Shared course ratings](#shared-course-ratings).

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

This is optional. Without it, a student's ratings stay with their own plan, and **Course ratings** works the same.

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

**What is stored:** the class code, the rating, the quarter it was taken, a code made from a random ID that the student's browser keeps, and whether the student agreed to have each rating listed. No name, email, grade, major, plan or time. Turning the switch off, or **Start over**, deletes that student's rows.

**What to know:**

- There's no login, so the app can't check that someone took a class, and a person who uses two browsers can rate twice. The app says so next to every average.
- A student who clears their browser's data can't take their ratings back anymore. The app warns them.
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

## Plain Python

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
make app
```

Then open <http://localhost:8501>. Set `APP_PASSWORD` in your shell to try the password screen.
