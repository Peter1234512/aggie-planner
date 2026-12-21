# Run your own copy

There are three ways to run the planner. All three run the same app.

| Way | Good for | What you need |
| --- | --- | --- |
| Streamlit Community Cloud | Opening it from any phone or laptop | A GitHub account connected to Streamlit |
| Docker | A home server, a NAS or a small cloud machine | Docker with Compose |
| Plain Python | Trying it on your own computer | Python 3.12 or 3.13 |

Your plan is stored in your browser and in the file you save with **Save my plan**. None of these servers keep your classes or grades. The server keeps only a cache of public Rate My Professors ratings.

## Streamlit Community Cloud

1. Go to [share.streamlit.io](https://share.streamlit.io) and choose **Create app**.
2. Pick this repository, the branch you want to deploy, and `streamlit_app.py` as the main file.
3. Under **Advanced settings**, choose Python 3.13.
4. Choose **Deploy**. Every new commit pushed to that branch redeploys the app by itself.

To add a password, open the app's **Settings**, then **Secrets**, and add

```toml
APP_PASSWORD = "pick-a-long-password"
```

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
- The `planner-data` volume holds the ratings cache. Deleting it is safe.
- Set `AGGIE_RATINGS=off` in `.env` if the server must never contact Rate My Professors.

### Sharing it beyond your computer

`compose.yaml` lets only the computer running Docker open the app. To reach it from your phone or from the internet, put it behind a web server that adds HTTPS, and set a password. With [Caddy](https://caddyserver.com), the whole configuration is

```
planner.example.com {
    reverse_proxy 127.0.0.1:8501
}
```

Caddy gets the HTTPS certificate for you. Don't open port 8501 straight to the internet: without HTTPS, the password travels in plain text.

The password keeps strangers out of a small, personal copy. It is one shared password, not separate accounts. If several people will use your copy, Streamlit's built-in sign-in (`st.login`, with Google or another OpenID provider) is the stronger choice.

## Plain Python

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
make app
```

Then open <http://localhost:8501>. Set `APP_PASSWORD` in your shell to try the password screen.
