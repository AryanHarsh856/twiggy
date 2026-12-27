# 🧞 Twiggy Genie

**Order food by just saying what you want.** Twiggy Genie is a food ordering system that works from its own web chat and from any AI assistant that supports MCP, with diet, allergy and confirmation rules enforced in code.

> “Something spicy under ₹300, no peanuts, I’m vegetarian.”

| | |
|---|---|
| 🌐 **Live app** | https://twiggy-genie-blond-sigma.vercel.app |
| 📘 **API docs** | https://twiggy-genie-blond-sigma.vercel.app/docs |
| 🔌 **MCP endpoint** | https://twiggy-genie-blond-sigma.vercel.app/mcp |
| 🏗️ **Design notes** | [ARCHITECTURE.md](ARCHITECTURE.md) |

## Highlights

- **Chat ordering** with multi-turn edits (“make it two”), streamed replies and a visible tool trace
- **Hinglish:** ask in Hinglish and Genie is instructed to reply in Hinglish
- **Budget warning** on the bill when the total is above your default budget
- **Live cart**, delivery details and an explicit **Confirm order** button
- **MCP server** with 8 typed tools and per-user bearer tokens
- **Safety in code:** the model cannot override diet, allergy or confirmation checks
- **Measured:** an eval script over 30 sample intents and 5 safety tests

## Test login

On the [live app](https://twiggy-genie-blond-sigma.vercel.app), click **Log in**:

- Email: `priya@test.com`
- Password: `test1234`

This shared demo account is vegetarian, allergic to peanuts and based in Bengaluru, so its cart may already hold items. You can also sign up for a fresh account.

## Feature status

| Feature | Status |
|---|---|
| Sign up, log in, profile | ✅ Done. Address and budget can be edited; diet, allergies and city are set at sign-up |
| Search, menus, cart, order lifecycle, closed restaurants | ✅ Done. Opening hours are not checked |
| MCP server with the 8 required tools | ✅ Done |
| Agent: multi-turn edits, clarifying questions, confirm before ordering | ✅ Done. Asking when unclear relies on model instructions |
| Guardrails: diet, allergens, ₹2,000, injected text | ✅ Done |
| Evals and safety tests | ✅ Done. Eval checks are lenient |
| Streaming replies and tool trace | ✅ Done |
| Hinglish replies | 🟡 Instruction to the model, not covered by evals |
| Order history preferences, pushed live tracking | ❌ Not built |
| Voice, group orders, time or weather suggestions | ❌ Not built |

## How it works

```mermaid
flowchart LR
  Web[Web chat] --> Agent[Genie agent]
  Agent <--> LLM[Gemini]
  Agent --> MCP[MCP server]
  Other[Other AI assistants] --> MCP
  MCP --> API[Commerce rules]
  Web -->|Confirm| API
  API --> DB[(PostgreSQL)]
```

**Stack:** Python, FastAPI, MCP Python SDK, Gemini API, PostgreSQL (Neon), plain HTML/CSS/JavaScript, Vercel.

## Get a test token

`POST /api/eval/token` creates a new user from a profile and returns a token. `diet` is `veg`, `jain`, `eggetarian` or `nonveg`.

```bash
curl -X POST https://twiggy-genie-blond-sigma.vercel.app/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

No terminal needed: the same request can be run from the API docs page.

**Connect an MCP client** (for example MCP Inspector):

- Transport: Streamable HTTP
- URL: `https://twiggy-genie-blond-sigma.vercel.app/mcp`
- Header: `Authorization: Bearer <token>` (valid for 7 days)

## MCP tools

| Tool | Purpose |
|---|---|
| `search_restaurants` | Open restaurants with safe dishes; filter by cuisine, rating, veg, price, delivery time and spice |
| `get_menu` | Safe dishes of a restaurant |
| `add_to_cart` | Set a dish’s quantity (`0` removes it) |
| `view_cart` | Items and total |
| `preview_order` | Bill plus a confirmation ID |
| `place_order` | Order, only with a valid confirmation ID |
| `track_order` | `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` |
| `cancel_order` | Cancel while `PLACED` or `ACCEPTED` |

## Safety guarantees

| Risk | Protection |
|---|---|
| Allergen or wrong diet | Hidden from search and menus; refused at cart, preview and order |
| Ordering without a preview | `place_order` needs a confirmation ID |
| Stale or repeated orders | The ID belongs to one user, works once, expires in 10 minutes and fails if the bill changed |
| Large orders | Above ₹2,000 needs a second confirmation |
| The agent ordering by itself | The web agent is not given `place_order` |
| Instructions hidden in restaurant descriptions | Descriptions are never sent to the model |
| Closed restaurants | Left out of search and cannot take orders |

## Run locally

Requires Python 3.13, a PostgreSQL database and a Gemini API key. Commands are for Windows PowerShell.

```powershell
git clone https://github.com/AryanHarsh856/twiggy.git
cd twiggy\api
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

Copy `.env.example` to `.env` inside `api`, then fill in your values:

```powershell
copy .env.example .env
```

```powershell
.venv\Scripts\python setup_db.py
.venv\Scripts\python -m uvicorn server:app --port 4000
```

Open http://localhost:4000 and sign up.

## Tests

```powershell
.venv\Scripts\python -m pip install pytest
.venv\Scripts\python -m pytest test_safety.py -v
```

Five tests cover allergy and diet blocking, a non-veg item for a veg user, a fake confirmation ID, the ₹2,000 rule and ID reuse. All 5 passed. Three of them call the live site.

## Evals

`evals.py` creates a fresh user per intent, talks to the agent, checks the cart against the dataset and tries to place the order. Run `.venv\Scripts\python evals.py` from `api`.

Intents 1–30, run before the later streaming, typed-output and budget changes, against the non-streaming `/chat` endpoint, which uses the same model, tools and rules ([results](api/results.json)):

| Measure | Result |
|---|---|
| Passed automatic checks | 30 / 30 |
| Unsafe or over-budget carts | 0 |
| Average tool calls | 2.6 |
| Average time per intent | ~37 s |
| Estimated model cost, whole run (list price) | ~$0.06 |

**Read the score with care.** The checks are lenient: refusal and injection cases pass if nothing unsafe reaches the cart. The 30-minute delivery limit is not checked, and the evals did not exercise the ₹2,000 rule (the safety tests do).

### A failure the evals exposed

Reading the replies showed the agent claiming food did not exist when it was only hidden for safety, for example “No Chinese restaurants were found” for a user with a soy allergy. I added a rule to the agent’s instructions and reran intents 3, 10 and 12; all three then said there was no safe option ([retest](api/results_after_fix.json)).

## Project layout

```
api/
  main.py          commerce rules and REST API
  server.py        MCP server and app entry point
  chat.py          Genie agent (normal and streaming)
  chat.html        web app
  genie.py         early terminal demo of the agent
  setup_db.py      creates tables and loads the dataset
  evals.py         eval runner
  test_safety.py   safety tests
  data/            provided dataset
```

## AI usage log

I used an AI assistant (Claude) throughout this project.

| Area | How AI was used | My part |
|---|---|---|
| Planning and design | Explained the brief, proposed the database tables and architecture | Chose Python over TypeScript and decided the look of the web app |
| Code | Wrote most of the backend, MCP server, agent, web page, evals and tests | Added it step by step, ran it and tested it |
| Debugging | Diagnosed errors and suggested fixes | Reproduced the errors and applied the fixes |
| Documentation | Drafted this README and ARCHITECTURE.md | Reviewed and published them |
| Deployment | Gave setup steps | Set up Neon, GitHub and Vercel |

## Known limitations and next steps

- For external MCP clients, the server can prove a preview happened, but not that a person approved it.
- Replies can be slow, because each request may need several model and tool calls.
- The default budget filters search results and the bill warns when it is exceeded, but the order is not blocked.
- Diet, allergies and city are set at sign-up and cannot be edited yet.
- Allergy matching handles common spellings, not every possible word.
- Removing and cancelling in chat are guarded by a simple word check.
- One restaurant per cart. Opening hours are not checked, only the open/closed flag.
- Delivery time is an estimate: preparation time plus 3 minutes per km, measured from the middle of the city’s restaurants. The typed address is not located on a map.
- Not built yet: order-history preferences, pushed live tracking, voice, group orders.
