# Architecture

Twiggy Genie has one rule at its centre: **the language model may suggest, but code decides.**

## Overview

```mermaid
flowchart TD
  Web["Web app<br/>chat.html"] -->|"/chat/stream"| Agent["Genie agent<br/>chat.py"]
  Web -->|"Confirm: /order<br/>cart, profile"| API["Commerce rules<br/>main.py"]
  Agent <--> LLM["Gemini"]
  Agent -->|"MCP over HTTPS"| MCP["MCP server<br/>server.py"]
  Other["Other AI assistants"] -->|"MCP over HTTPS"| MCP
  MCP --> API
  API --> DB[("PostgreSQL<br/>Neon")]
```

It is a single FastAPI app deployed on Vercel. All business rules live in `main.py`, so the web app and every MCP client pass through the same checks.

| Component | Responsibility |
|---|---|
| `main.py` | Sign up, login, search, cart, ordering, tracking and safety rules |
| `server.py` | 8 typed MCP tools, token check on `/mcp`, app entry point |
| `chat.py` | Agent loop: model → tool → result → reply, streamed line by line |
| `chat.html` | Login, chat, tool trace, live cart, Confirm button |

## Placing an order

```mermaid
sequenceDiagram
  actor User
  participant Web
  participant Agent
  participant Server
  User->>Web: "order it"
  Web->>Agent: message
  Agent->>Server: preview_order (MCP)
  Server-->>Agent: bill and confirmation ID
  Agent-->>Web: streamed reply and bill
  Web-->>User: bill with Confirm button
  User->>Web: clicks Confirm
  Web->>Server: POST /order with the ID
  Server->>Server: check ID, rebuild bill, compare
  Server-->>Web: order number
```

The ID must belong to the user, be unused and unexpired, and the rebuilt bill (address, items, prices) must match the preview. A new preview retires older ones. The order is saved and the ID used up in one database transaction.

## Data model

```mermaid
erDiagram
  restaurants ||--o{ dishes : serves
  users ||--o{ tokens : has
  users ||--o{ cart_items : holds
  dishes ||--o{ cart_items : "appears in"
  users ||--o{ confirmations : previews
  confirmations ||--o| orders : becomes
  users ||--o{ orders : places
```

Passwords are hashed with bcrypt and tokens with SHA-256. The user is always identified from the token, never from a tool’s input.

## Key decisions

| Decision | Why |
|---|---|
| Confirmation ID enforced by the server | A model can make mistakes or be tricked. Without a valid ID, no order is created |
| Web agent has no `place_order` tool | On the web, only the user’s click orders |
| Safety checks repeated at search, menu, cart, preview and order | The cart or profile can change between steps |
| Restaurant descriptions never returned by tools | Removes that route for prompt injection |
| Agent uses the public MCP tools | One tool path for Genie and external assistants |
| Order status calculated from elapsed time | No background worker is needed on serverless hosting |
| Stateless MCP server | Any serverless instance can serve any request |

## Ask or act

The agent is instructed to act on clear requests and to ask one question when a request is unclear. When nothing safe matches, it is told to say so rather than claim the food does not exist. It is also told to reply in Hinglish to Hinglish messages. These are instructions to a model, so they guide behaviour but do not guarantee it. Anything that must never happen is enforced in code.

## Trade-offs

- **External clients call `place_order` themselves.** The server can prove a preview happened, not that a person agreed. Above ₹2,000 they must also pass an explicit `confirm_large` flag.
- **Calling tools over HTTP** keeps one path for all assistants but adds delay.
- **Removal and cancel guards** check the user’s message for keywords. This is simple and imperfect.
- **One cart table and one restaurant per cart** keeps the model small.
- **Delivery time** is estimated from preparation time and straight-line distance from the middle of the city, not from the typed address.
- **Budget** filters search and adds a warning to the bill. It does not block an order, because the user still has to confirm it.

## With more time

A confirm step for removals and cancellations, order history preferences, pushed live tracking, faster replies and stricter automated evals.
