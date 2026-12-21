# Aggie Course Planner on Streamlit

The public Streamlit companion runs the planner’s route and timetable engines with fictional coursework. It exposes route choices, prerequisite and retake behavior, AP units, petition milestones, graduation projections, and a sample timetable through Streamlit’s Agent API. The app has no transcript entry, account storage, or external write actions.

## Run locally

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/streamlit run streamlit_app.py
```

The local Streamable HTTP MCP endpoint is `http://localhost:8501/_stcore/agent/mcp`. Use `interact` to open the demo and change its inputs. Use `get_data` for tables exposed in the session.

## Deploy on Streamlit Community Cloud

Select this repository, branch `streamlit-mcp`, entry point `streamlit_app.py`, and Python 3.14. The repository’s Streamlit configuration enables the Agent API. This fictional demo is available over anonymous MCP. OAuth setup for a downstream client is separate.

[Streamlit Agent API and MCP documentation](https://docs.streamlit.io/develop/concepts/configuration/agent-api-mcp)
