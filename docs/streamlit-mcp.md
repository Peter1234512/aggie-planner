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

Select this repository, the Streamlit deployment branch, entry point `streamlit_app.py`, and Python 3.14. The repository’s Streamlit configuration enables the Agent API.

## Require sign-in for MCP

Register a dedicated Auth0 API with RS256 signing and identifier `https://aggie-planner-mcp.streamlit.app/~/+/_stcore/agent/mcp`. Add the API permission `planner:read`. Enable the Resource Parameter Compatibility Profile for the Auth0 tenant so the MCP resource URL becomes the access-token audience.

Configure your MCP client’s authorization code flow with PKCE. For a predefined Auth0 client, use the exact callback URL displayed by the MCP client and grant that client `planner:read` for the planner API. For ChatGPT Client ID Metadata Document registration, use the metadata URL shown in the ChatGPT connection settings and grant that client access to the planner API.

Set these entries in Streamlit Community Cloud **App settings → Secrets**.

```toml
MCP_OAUTH_ISSUER = "https://YOUR-TENANT.us.auth0.com/"
MCP_OAUTH_RESOURCE = "https://aggie-planner-mcp.streamlit.app/~/+/_stcore/agent/mcp"
```

Both values are public metadata. The Streamlit app validates Auth0 signatures using the tenant’s published keys and requires a user access token for the exact MCP resource. A client secret, if needed for a predefined confidential client, belongs in the MCP client’s settings.

Verify that an unauthenticated MCP request returns HTTP 401 with a `WWW-Authenticate` header, the protected resource metadata returns JSON, and your connector can sign in and list the `interact` and `get_data` tools. The browser dashboard displays the fictional sample and remains publicly accessible.

[Streamlit Agent API and MCP documentation](https://docs.streamlit.io/develop/concepts/configuration/agent-api-mcp)

[Auth0 for MCP](https://auth0.com/ai/docs/mcp/overview)

[ChatGPT MCP authentication](https://developers.openai.com/plugins/build/auth)
