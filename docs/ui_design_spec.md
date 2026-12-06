# ProjectPulse Assist: Phase 7 UI design specification

Status: **v1.2, implemented, verified and acceptance-audited in Phase 7** · Design reference: the Phase 7 design override and the consolidated acceptance requirements (no screenshots were supplied or requested) · Synthetic demo only.

ProjectPulse is a modular skill for a host enterprise assistant. The prototype UI therefore shows a **familiar corporate-assistant shell**: a blue header, a light-grey history sidebar, a white conversation workspace and a bottom composer with a two-column helper command menu. The skill's four capabilities render as compact components inside assistant messages. The design is original: no third-party logos, no proprietary branding, and no claim of integration with any real assistant product.

---

## 1. Inspection summary (before Phase 7)

| Area | Found | Consequence |
|---|---|---|
| `app.py` (764 lines) | A plain developer preview: the Streamlit sidebar holds the persona and project selectors, retrieval settings and about 40 example buttons; a single chat per (persona, project); `st.chat_message`; and all capability renderers in one file. | Renderers are reused and restyled, and moved into `ui/`. The sidebar is rebuilt as chat history. |
| `PulseSession` | One history per (persona, project); explicit typed actions; re-authorised citations (`open_citation`). | One `PulseSession` **per conversation** gives many chats per scope with no backend change. |
| Command registry (`core/commands.py`) | `/pulse` (discovery) plus one command per project manifest (`/pulse_project_1..3`). Discovery is membership- and role-filtered (`_discovery`, `_capabilities`). | The helper menu lists **only** `/pulse` and the persona's authorised project commands. A new read-only `PulseSkill.command_catalogue(context)` returns the same filtered data without adding a chat turn. |
| Streamlit 1.68 | `st.bottom`, keyed containers (`.st-key-*` CSS classes), horizontal containers, `st.popover`, `st.pills`, `st.logo`, `text_input(live=True)`, theme config (fonts, radii, sidebar colours). | The whole shell is buildable with native components plus scoped CSS. No custom component and no framework migration. |
| Tests | 32 AppTest UI tests use the keys `persona_select`, `project_select_*`, `ex-N` and the `chat_input`. | These keys are kept where the control still exists; changed assertions are documented in the handoff. |

## 2. Layout hierarchy

```
App (full viewport)
├── Header (fixed, full width, 56 px, #003399)              ui/shell.py: render_header
│   ├── Logo mark (original "pulse" glyph) + "ProjectPulse Assist" (white)
│   └── Avatar button (initials, circular) → Profile popover  (persona, project, retrieval, offline status)
├── Sidebar (st.sidebar, 264 px, #F5F6F8, top offset 56 px)  ui/shell.py: render_sidebar
│   ├── Sidebar header: sparkle icon (st.logo) · collapse control (native)
│   ├── Search (live filter)
│   ├── ▾ Favourites (expander) → conversation rows
│   ├── ▾ Chats (expander, scrollable) → conversation rows (selected = #DCE8F5 + 3 px blue left edge)
│   └── [ New Chat ] primary blue, anchored at the bottom
└── Workspace (white, centred column, max 960 px)
    ├── Context strip: project · role · retrieval mode · "Synthetic demo"   (one 28 px line)
    ├── Empty state (greeting + 3–4 role-appropriate suggestions + "/pulse" hint)  OR
    ├── Conversation thread
    │   ├── User turn: right-aligned grey bubble (max 70 %)
    │   └── Assistant turn: "ProjectPulse" heading + status chip, then body (no bubble)
    │        ├── Capability component (Navigator | Export | Sprint | Handover)
    │        ├── Sources: [pill][pill]… (+N more) → re-authorised evidence panel
    │        └── Actions: copy · favourite chat · retry (icons)
    ├── Action notice (result of the last explicit action)
    └── Workflow items (expander: approvals, knowledge-gap reviews), only when relevant
Bottom area (st.bottom, pinned)
    ├── Helper command menu (two columns, 300 px) when open
    ├── Composer: [+] [ message input ……………… ] [send]   56 px
    └── Footer: name · version · About · Data & access · Demo limitations   ~36 px
```

## 3. Wireframes (text)

### 3.1 Empty conversation

```
┌──────────────────────────────────────────────────────────────────────────────────────────┐
│ ◆ ProjectPulse Assist                                                             ( KS ) │  56px #003399
├───────────────────────┬──────────────────────────────────────────────────────────────────┤
│ ✦                  «  │  Project Phoenix · Data Engineer · Retrieval: Hybrid · Synthetic │  context strip
│ ┌───────────────────┐ │                                                                  │
│ │ 🔍 Search chats    │ │                                                                  │
│ └───────────────────┘ │                Hello Karthik, how can I help today?              │
│ ▾ Favourites          │      ProjectPulse is active for Project Phoenix (Data Engineer). │
│   No favourites yet   │                                                                  │
│ ▾ Chats               │      [Who approves production deployments?]                     │
│ ▌New chat             │      [How is the current sprint progressing?]                   │
│                       │      [Can I transfer Tier 3 data from EU to India?]             │
│                       │      [I am new to this project. Where should I start?]          │
│                       │                                                                  │
│                       │      Press + to browse /pulse commands.                          │
│                       │  ┌────────────────────────────────────────────────────────────┐ │
│ ┌───────────────────┐ │  │ +  Ask ProjectPulse a question or type /pulse           ➤ │ │  composer 56px
│ │     New Chat      │ │  └────────────────────────────────────────────────────────────┘ │
│ └───────────────────┘ │  ProjectPulse Assist · prototype v0.0.1 · About · Data & access · Limitations │
└───────────────────────┴──────────────────────────────────────────────────────────────────┘
```

### 3.2 Active conversation

```
│ ▾ Chats               │  Project Phoenix · Data Engineer · Retrieval: Hybrid · Synthetic │
│ ▌Can I transfer Tie…☆ │                                 ┌──────────────────────────────┐ │
│  What is blocking S…★ │                                 │ Can I transfer Tier 3 data   │ │  user, right
│                       │                                 │ from EU to India?            │ │
│                       │                                 └──────────────────────────────┘ │
│                       │  ◆ ProjectPulse   Export Gatekeeper                              │  assistant, left
│                       │  ▌APPROVAL_REQUIRED · T3 · EU → IN                (amber edge)    │
│                       │   Transfer authorised? No   Approval required Yes   POL-EXP-09    │
│                       │   Approver Ananya Rao · SLA 48 h                                  │
│                       │   Required controls: • Tokenise … • …                             │
│                       │   [ Request approval (explicit form) ]                            │
│                       │  Sources: (POL-EXP-09) (EXR-PHX-T3-EU-IN) (SOP-EXP-01) +2         │
│                       │  ⧉  ☆  ↻                                                          │
```

### 3.3 Expanded helper command menu (plus pressed)

```
│  ┌─────────────────────────────────────┬──────────────────────────────────────────────┐   │
│  │ [ Type / to filter              ]   │ /pulse_project_1                          ✕  │   │
│  │ Available Commands                  │ Project Phoenix: Customer Churn Analytics.   │   │
│  │ ⚡ /pulse                           │ How to use                                   │   │
│  │    Discover your authorised proj…   │   Run it to make Phoenix the active project, │   │
│  │▌📁 /pulse_project_1      (pale blue)│   or follow it with a question.              │   │
│  │    Project Phoenix: Customer Ch…    │ What it does                                 │   │
│  │ 📁 /pulse_project_2                 │   Loads Phoenix context for your role …      │   │
│  │    Project Atlas: Supply Chain …    │ Examples                                     │   │
│  │                                     │   [Who approves production deployments?]     │   │
│  │                                     │ [ Activate /pulse_project_1 ]                │   │
│  └─────────────────────────────────────┴──────────────────────────────────────────────┘   │
│  ┌────────────────────────────────────────────────────────────────────────────────────┐   │
│  │ +  Ask ProjectPulse a question or type /pulse                                    ➤ │   │
```

### 3.4 Collapsed sidebar

```
┌──────────────────────────────────────────────────────────────────────────────────────────┐
│ ◆ ProjectPulse Assist                                                             ( KS ) │
├──────────────────────────────────────────────────────────────────────────────────────────┤
│ »  Project Phoenix · Data Engineer · Retrieval: Hybrid · Synthetic                       │
│                         (workspace takes the full width)                                 │
```

The native collapse control hides the sidebar completely. A small expand control (») is pinned below the header at the top left.

### 3.5 Profile and project selection (avatar pressed)

```
                                                              ┌──────────────────────────────┐
                                                              │ (KS) Karthik S.              │
                                                              │      Data Engineer · PHX     │
                                                              │ Simulated persona (not real  │
                                                              │ sign-in)                     │
                                                              │ Demo persona   [Karthik S.▾] │
                                                              │ Active project [Phoenix   ▾] │
                                                              │ ── Settings ──               │
                                                              │ Retrieval ( BM25 | Semantic | Hybrid ) │
                                                              │ Offline · offline-template · no network │
                                                              └──────────────────────────────┘
```

## 4. Design tokens (`ui/theme.py`)

| Token | Value | Use |
|---|---|---|
| `header_bg` | `#003399` | Header |
| `primary` | `#0055B8` | Primary buttons, accents, links, selected edge |
| `sidebar_bg` | `#F5F6F8` | Sidebar, user bubble, helper left column |
| `surface` | `#FFFFFF` | Workspace, composer, panels |
| `selected_bg` | `#DCE8F5` | Selected conversation and selected command |
| `text` | `#333333` | Body |
| `text_muted` | `#64748B` | Captions, descriptions, footer |
| `border` | `#D5DAE1` | All 1 px borders |
| `ok` / `ok_bg` | `#1E7B34` / `#E8F3EB` | ALLOWED, success, done |
| `warn` / `warn_bg` | `#9A6700` / `#FFF6E0` | APPROVAL_REQUIRED, pending, possible gap |
| `bad` / `bad_bg` | `#B42318` / `#FDECEA` | BLOCKED, access denied, blocked items |
| Font | `"Segoe UI", -apple-system, "Helvetica Neue", Arial, sans-serif` | Everything (code: `Consolas, monospace`) |
| Sizes | body 14 px · captions 12 px · message heading 14 px/600 · welcome 22 px/600 | |
| Radii | 4 px (controls, pills) · 6 px (composer, panels) · 50 % (avatar) | No large rounding |
| Spacing | 4 / 8 / 12 / 16 / 24 px scale | |
| Shadows | Only the popover and helper panel: `0 2px 8px rgba(0,0,0,.08)` | No decorative shadows or gradients |

The same palette is in `.streamlit/config.toml` (`[theme]`, `[theme.sidebar]`), so native widgets use it before any CSS runs.

### Component dimensions

| Component | Target | Implementation |
|---|---|---|
| Header | 56 px | Fixed `div`; the native header shares its height and colour underneath |
| Sidebar | 264 px (248 px under 1200 px wide) | `section[data-testid=stSidebar]` width, offset by the header height |
| Conversation row | 32 px, single line, ellipsis | Keyed buttons `conv_*` / `convsel_*` |
| Workspace column | up to 960 px, centred | `.block-container` max-width |
| Composer | 56 px (grows with multiline input) | Keyed container `composer` (bordered box) holding `+` and `st.chat_input` |
| Helper menu | 300 px tall; left column 40 %, right 60 % | Keyed container `helper`, columns, scrollable list |
| Footer | about 36 px | Horizontal container with tertiary popover buttons |

## 5. Interaction states

| Element | Default | Hover | Selected / active | Disabled |
|---|---|---|---|---|
| Conversation row | Transparent, `#333` | `#E9ECF1` | `#DCE8F5`, 3 px `#0055B8` left edge, 600 weight | — |
| Command row | Transparent | `#E9ECF1` | `#DCE8F5` + blue edge | — |
| Primary button | `#0055B8`, white | `#00449A` | — | 40 % opacity |
| Icon buttons (copy, star, retry, +) | `#64748B` outline icon | `#0055B8` | Star filled when the chat is a favourite | Not rendered (only working controls are shown) |
| Source pill | White, 1 px border | Blue border | `#DCE8F5`, opens the evidence panel | — |
| Composer | 1 px `#D5DAE1` | — | Focus: 1 px `#0055B8` | Spinner while answering |

## 6. Streamlit limitations and the alternatives chosen

| Requirement | Limitation | Alternative implemented |
|---|---|---|
| Header spanning the sidebar | The native header covers only the main area | A fixed `div` (static, trusted markup only) at the top; the sidebar and main area are offset by 56 px. The interactive avatar is a native `st.popover` in a keyed container fixed over the header. `st.html` sanitises inline SVG away, so the logo glyph is a data-URI `<img>`. |
| Collapse control | The expand button lives in the native toolbar | Only the toolbar's other children are hidden. The expand button is pinned below the header (prototyped and verified in Chromium). |
| Narrow "rail" when collapsed | Native collapse hides the sidebar completely | Full collapse plus a pinned expand control (§3.4). Documented deviation. |
| Plus icon inside the input | `st.chat_input` has no prefix slot, and its file option would be an uploader (forbidden) | The keyed `composer` container draws the border; the `+` icon button and a borderless `chat_input` sit inside it. The send arrow is the native one. |
| Insert a command into the composer | `chat_input` cannot be pre-filled from Python | The helper menu **activates** a command (sends it through `PulseSession.ask`), and example questions are sent as `/<command> <question>`. Typing `/pulse` by hand also works. |
| Copy response | No clipboard API without custom JS (and iframe clipboard is unreliable) | The copy icon opens a popover with the plain-text answer in `st.code`, whose built-in copy button copies it. |
| No download/export controls | Charts and tables carry a native toolbar with download | `stElementToolbar` is hidden; the brief allows only working, in-scope controls. |
| Page must not shift under the fixed header | The document could scroll programmatically | `html, body { overflow: hidden }`: only the conversation area (`stMain`) scrolls. |
| Font override | A global `*` font rule replaced the Material Symbols icon font (icons rendered as words) | The font is set on `html`, `body` and the app root only; icons inherit their own font. |
| Right-aligned user messages | `st.chat_message` has no alignment option | Each turn is wrapped in a keyed container (`turnu_*` / `turna_*`), and scoped CSS reverses the user row and hides the assistant avatar. |
| New Chat anchored at the bottom | The sidebar is a scroll container | The keyed `newchat` container is `position: sticky; bottom: 0` with a sidebar-coloured background. When history is short it sits just below the lists. |
| Exact pixel heights | Streamlit adds its own padding | CSS overrides on keyed classes; targets are approximate (§4). |
| Narrow windows | Streamlit collapses the sidebar automatically below about 768 px | Accepted. Verified at 1280 px and 1440 px. |

CSS selectors use only `data-testid` attributes and `st-key-*` classes, never generated `emotion` class names, so they survive minor Streamlit upgrades.

## 7. Component-to-backend mapping

| UI component | Backend call (all through `PulseSession`, never `projectpulse.data`) | Contract / authorisation |
|---|---|---|
| Profile: persona list | `skill.persona_options()` | Trusted fixtures; simulated identity |
| Profile: project list | `skill.authorised_projects(persona)` → `session.select_project` | Membership-checked; generic denial |
| Helper menu commands | `session.command_catalogue()` → `PulseSkill.command_catalogue` (new, read-only) | Same filter as `/pulse` discovery: authorised projects and the capabilities the role is granted |
| Activate command / example | `session.ask("/pulse_project_n [question]")` | Existing `CommandRouter` and facade |
| Message send / retry | `session.ask(text)` | Chat is read-only: retry can never repeat a state change |
| Navigator component | `resp.data["navigator"]` | Structured RACI, approvals and procedures |
| Export component | `resp.data["export_decision"]`, `available_actions` | Deterministic decision; request is an explicit form → `submit_export_approval` |
| Sprint component | `resp.data["sprint_pulse"]`, `view` | Authorised projections; mock label |
| Handover component | `resp.data["handover" / "onboarding" / "quiz" / "quiz_results" / "knowledge_gap"]` | Typed actions: `update_onboarding_item`, `submit_quiz`, `submit_knowledge_gap` |
| Sources and evidence | `resp.citations` → `session.open_citation(id)` | Re-authorised on every open against the **current** persona and project |
| Workflow items | `export_approval_requests`, `decide_export_approval`, `knowledge_gap_requests`, `respond_to_knowledge_gap`, `review_knowledge_gap` | Designated approver or expert only; confirmation required. Approve and reject appear only with `can_decide`/`can_review`. The release control appears only with the new per-request `can_respond` hint (computed from identity in `KnowledgeGapService.view`; `respond` still enforces it). |
| Context strip | `skill.retrieval_status()`, `resp.data["retrieval"]` | Reports the mode actually used and any fallback |
| Footer panels | Static text plus `skill.provider_name`, `retrieval_status()` | No external links |

The UI never decides, filters or summarises anything itself. It only displays what the facade returned.

## 8. Session state, conversation isolation and reruns

| Key (`st.session_state`) | Holds | Notes |
|---|---|---|
| `conversations` | `ui.conversations.ConversationStore` | Framework-independent, unit-tested |
| `helper_open`, `helper_selected` | Helper menu toggle and the selected command | The selection is reset if it is no longer in the filtered or authorised list |
| `pending_question` | A question queued by a suggestion, example or retry | Consumed exactly once at the end of the run |
| `retrieval_mode` | Preferred ranking mode | Grants nothing; the facade reports the mode used |
| Widget keys | Include the conversation ID and turn index (`quiz-<conv>-<n>`, `src-<conv>-<n>`) | Unique across reruns and conversations |

**Conversation model.**
- A `Conversation` owns one `PulseSession` (unique `session_id`) bound to one persona. Its scope is `(persona, session.active_project_id)`.
- The sidebar, search and favourites list only the conversations in the **current persona and active project** scope. Other personas' chats are never listed, searched or opened.
- Opening a conversation re-validates its persona; a mismatch is refused.
- **New Chat** reuses the current conversation if it is still empty.
- Switching persona opens that persona's most recent conversation in its home project, or a new one.
- Choosing another project in the profile switches the current conversation if it is empty. Otherwise it opens a new conversation for that project, so a thread never mixes projects.
- Interactive forms (request approval, checklist, quiz, gap) render only on the latest turn, as in Phase 6. Retrying sends the same **question text** again; buttons and forms are never replayed.
- Everything is in memory for the browser session only: nothing is written to disk except the existing Phase 3–6 runtime workflow stores.

## 9. Staged implementation

1. Tokens and reusable styling (`ui/theme.py`, `.streamlit/config.toml`).
2. Header and shell (`ui/shell.py`).
3. Sidebar: search, favourites and history (`ui/conversations.py`, `ui/shell.py`).
4. Workspace and bottom composer.
5. Helper command menu and `/pulse` activation (`ui/commands.py`, `PulseSkill.command_catalogue`).
6. Capability components (`ui/components.py`).
7. Interactive workflows (`ui/workflows.py`).
8. Responsive refinement, screenshot review at 1280 px and 1440 px, and regression tests.

## 10. Verification and refinement (after implementation)

The running application was inspected in headless Chromium (Playwright, installed only in a scratch environment and not a project dependency) at **1280 px** and **1440 px**. The screenshots are in `docs/ui_screenshots/` (`<n>_<view>_<width>.png`, synthetic data only):

| # | View | File |
|---|---|---|
| 1 | Empty conversation | `01_empty_conversation_*.png` |
| 2 | Normal conversation (Navigator) | `02_normal_conversation_*.png` |
| 3 | Helper command menu open (`/pulse` selected) | `03_helper_menu_open_*.png` |
| 4 | Project command selected | `04_project_command_selected_*.png` |
| 5 | Export Gatekeeper response | `05_export_gatekeeper_*.png` |
| 6 | Sprint Pulse response | `06_sprint_pulse_*.png` |
| 7 | Handover response | `07_handover_*.png` |
| 8 | Knowledge-gap workflow: submit, expert review (MVP exception), published answer | `08a/08b/08c_*.png` |
| 9 | Profile and project menu | `09_profile_menu_*.png` |
| 10 | Collapsed sidebar | `10_collapsed_sidebar_*.png` |

Refinements made after inspecting the rendered app:
- Fixed the icon font, the missing header glyph, and the workspace and composer alignment (both 24 px padding, 960 px column).
- New Chat is anchored to the sidebar bottom through a flex column.
- User bubbles are right-aligned (auto margins were centring them).
- The helper's left column fills the panel height, and its close control sits at the right.
- The export explanation moved into an "Explanation and policy context" expander, so the decision card is primary.
- Raw JSON in handover package sections was replaced with structured renderers.
- Expanders inside messages are compact.
- The avatar initials no longer wrap, and the avatar keeps its contrast when focused.
- Heading anchor icons and chart and table download toolbars are hidden.
- The state chart is horizontal, so its labels are readable.
- The reviewer's readers multiselect shows role names.
- The release-response control is shown only to the designated expert.

The icon font (Material Symbols) and the system font stack are served locally; the UI makes no external requests, and works offline.

Known limitations (accepted):
- The collapsed sidebar hides completely; there is no icon rail.
- Commands are activated rather than inserted into the composer.
- Copy goes through a code box.
- Chats are kept in memory only and are lost on page reload.

## 11. Acceptance audit (v1.2)

The consolidated Phase 7 acceptance requirements were audited against the implementation; the matrix is in `docs/handoff.md` (Session 9). Refinements made:

- **Project commands in a used chat** (`/pulse_project_n …` typed or sent from a helper example) now open a new chat in that project, so a thread never mixes projects (`ConversationStore.ask`). In an empty chat the command switches in place; a denied command changes nothing.
- **One-shot forms.** The quiz, export request and knowledge-gap forms are recorded per conversation once their explicit action succeeds (`Conversation.submitted_forms`) and are not offered again on rerun. A quiz retake issues a new quiz form. The backend's own duplicate checks remain.
- **Actual retrieval mode** of the last answer is shown in the context strip ("last answer: …") next to the preference; each answer's caption still states the mode used and any fallback reason.
- **Missing estimates** are stated in the Sprint Pulse card ("Estimates complete" or "Missing estimates … not counted as zero").
- **Streamlit pinned** to the tested 1.68.0 on Python ≥ 3.11 (`requirements.txt`), because the scoped CSS depends on Streamlit's `data-testid` attributes and `st-key-*` classes.

Screenshots were regenerated after these changes at both widths.
