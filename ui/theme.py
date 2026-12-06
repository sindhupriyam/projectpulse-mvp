"""Design tokens and scoped CSS for the ProjectPulse Assist shell (Phase 7).

Presentation only. Selectors target stable ``data-testid`` attributes and the
``st-key-<key>`` classes Streamlit adds to keyed containers and widgets, never
generated class names. See docs/ui_design_spec.md §4 and §6.
"""

from __future__ import annotations

import base64

TOKENS = {
    "header_bg": "#003399",
    "primary": "#0055B8",
    "primary_hover": "#00449A",
    "sidebar_bg": "#F5F6F8",
    "surface": "#FFFFFF",
    "selected_bg": "#DCE8F5",
    "hover_bg": "#E9ECF1",
    "text": "#333333",
    "text_muted": "#64748B",
    "border": "#D5DAE1",
    "ok": "#1E7B34", "ok_bg": "#E8F3EB",
    "warn": "#9A6700", "warn_bg": "#FFF6E0",
    "bad": "#B42318", "bad_bg": "#FDECEA",
    "font": '"Segoe UI", -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif',
    "header_h": 56,
    "sidebar_w": 264,
    "content_w": 960,
}

#: Decision / workflow state -> (foreground, background) tokens. Colour is used only for meaning.
STATE_COLOURS = {
    "ALLOWED": ("ok", "ok_bg"), "APPROVAL_REQUIRED": ("warn", "warn_bg"), "BLOCKED": ("bad", "bad_bg"),
}

# The header mark: an original, neutral "pulse line" glyph (no third-party branding).
LOGO_SVG = (
    '<svg width="28" height="28" viewBox="0 0 28 28" aria-hidden="true">'
    '<rect x="1" y="1" width="26" height="26" rx="6" fill="#FFFFFF" fill-opacity="0.14" stroke="#FFFFFF" '
    'stroke-opacity="0.55"/><path d="M5 15h4l2.5-6 4 11 2.5-5H23" fill="none" stroke="#FFFFFF" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
)


def _logo_img() -> str:
    # st.html sanitises inline SVG away, so the glyph is embedded as a data-URI image.
    data = base64.b64encode(LOGO_SVG.replace('aria-hidden="true"', 'xmlns="http://www.w3.org/2000/svg"').encode()).decode()
    return f'<img class="pp-logo" alt="" width="28" height="28" src="data:image/svg+xml;base64,{data}">'


def header_html() -> str:
    """Static, trusted header markup (no user or record content is ever interpolated)."""
    return (f'<div class="pp-header" role="banner">{_logo_img()}'
            '<span class="pp-wordmark">ProjectPulse Assist</span>'
            '<span class="pp-proto">Prototype · synthetic data</span></div>')


def css() -> str:
    t = TOKENS
    h = t["header_h"]
    return f"""<style>
/* ---------- base ---------- */
html, body, [data-testid="stApp"] {{ font-family: {t['font']}; }}
/* Only the conversation area scrolls; the page itself never shifts under the fixed header. */
html, body {{ overflow: hidden !important; height: 100%; }}
[data-testid="stHeaderActionElements"] {{ display: none !important; }}
/* No download/export toolbars on charts and tables (only working, in-scope controls are shown). */
[data-testid="stElementToolbar"] {{ display: none !important; }}
/* Never override the icon font: Material Symbols glyphs would render as their ligature names. */
code, pre, [data-testid="stCode"] * {{ font-family: Consolas, "Courier New", monospace !important; }}
[data-testid="stApp"] {{ color: {t['text']}; background: {t['surface']}; }}
[data-testid="stMarkdownContainer"] p, [data-testid="stMarkdownContainer"] li {{ font-size: 14px; line-height: 1.5; }}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {{ font-size: 12px; color: {t['text_muted']}; }}

/* ---------- header (full width, above the sidebar) ---------- */
header[data-testid="stHeader"] {{ background: {t['header_bg']}; height: {h}px; min-height: {h}px; z-index: 999980; }}
[data-testid="stToolbarActions"], [data-testid="stMainMenu"], [data-testid="stDecoration"],
[data-testid="stStatusWidget"], [data-testid="stAppDeployButton"] {{ display: none !important; }}
.pp-header {{ position: fixed; top: 0; left: 0; right: 0; height: {h}px; background: {t['header_bg']};
  z-index: 999990; display: flex; align-items: center; gap: 10px; padding: 0 20px; color: #fff; }}
.pp-logo {{ display: block; }}
.pp-wordmark {{ font-size: 17px; font-weight: 600; letter-spacing: .2px; }}
.pp-proto {{ font-size: 11px; opacity: .75; border-left: 1px solid rgba(255,255,255,.35); padding-left: 10px; }}
.st-key-profile {{ position: fixed; top: 10px; right: 20px; z-index: 999999; width: auto !important; }}
.st-key-profile button {{ width: 36px; height: 36px; min-height: 36px; border-radius: 50% !important; padding: 0;
  background: #fff; color: {t['header_bg']}; border: 2px solid rgba(255,255,255,.7); font-weight: 600; font-size: 13px; }}
.st-key-profile button:hover, .st-key-profile button:focus, .st-key-profile button:focus-visible,
.st-key-profile button:active {{ background: {t['selected_bg']} !important; color: {t['header_bg']} !important; }}
.st-key-profile button p {{ color: {t['header_bg']}; }}
.st-key-profile button [data-testid="stIconMaterial"] {{ display: none; }}
.st-key-profile button p {{ white-space: nowrap; font-size: 13px; letter-spacing: .3px; }}
.st-key-profile button > div {{ justify-content: center; }}
[data-testid="stExpandSidebarButton"] {{ position: fixed !important; top: {h + 10}px; left: 10px; z-index: 999985;
  background: {t['sidebar_bg']}; border: 1px solid {t['border']}; border-radius: 4px; }}

/* ---------- sidebar ---------- */
section[data-testid="stSidebar"] {{ top: {h}px !important; height: calc(100vh - {h}px) !important;
  width: {t['sidebar_w']}px !important; min-width: {t['sidebar_w']}px !important; max-width: {t['sidebar_w']}px !important;
  background: {t['sidebar_bg']}; border-right: 1px solid {t['border']}; }}
section[data-testid="stSidebar"][aria-expanded="false"] {{ min-width: 0 !important; }}
[data-testid="stSidebarHeader"] {{ padding: 10px 12px 4px 16px; height: auto; }}
[data-testid="stSidebarCollapseButton"] {{ display: flex !important; visibility: visible !important; }}
[data-testid="stSidebarUserContent"] {{ padding: 0 12px 0 12px !important; }}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {{ gap: 4px; }}
[data-testid="stSidebar"] [data-testid="stExpander"] details {{ border: none; background: transparent; }}
[data-testid="stSidebar"] [data-testid="stExpander"] summary {{ padding: 4px 2px; background: transparent; }}
[data-testid="stSidebar"] [data-testid="stExpander"] summary p {{ font-size: 11px; font-weight: 600;
  text-transform: uppercase; letter-spacing: .5px; color: {t['text_muted']}; }}
[data-testid="stSidebar"] [data-testid="stExpanderDetails"] {{ padding: 0 0 4px 0; }}
.st-key-chatlist {{ max-height: calc(100vh - 420px); min-height: 80px; overflow-y: auto; overflow-x: hidden; }}
[class*="st-key-conv_"] button, [class*="st-key-convsel_"] button {{ width: 100%; min-height: 32px; height: 32px;
  justify-content: flex-start; text-align: left; border: none; border-left: 3px solid transparent; border-radius: 0 4px 4px 0;
  background: transparent; padding: 0 8px; color: {t['text']}; }}
[class*="st-key-conv_"] button:hover {{ background: {t['hover_bg']}; color: {t['text']}; }}
[class*="st-key-convsel_"] button {{ background: {t['selected_bg']}; border-left-color: {t['primary']}; font-weight: 600; }}
[class*="st-key-conv_"] button > div, [class*="st-key-convsel_"] button > div {{ justify-content: flex-start; min-width: 0; width: 100%; }}
[class*="st-key-conv_"] button p, [class*="st-key-convsel_"] button p {{ white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis; font-size: 13px; text-align: left; }}
[class*="st-key-convrow_"] {{ flex-wrap: nowrap !important; gap: 0 !important; align-items: center; }}
[class*="st-key-convrow_"] > div:first-child {{ flex: 1 1 auto; min-width: 0; }}
[class*="st-key-star_"] button, [class*="st-key-staron_"] button {{ border: none; background: transparent;
  min-height: 28px; height: 28px; width: 28px; padding: 0; color: #A0A8B5; }}
[class*="st-key-staron_"] button {{ color: {t['primary']}; }}
[class*="st-key-star_"] button:hover {{ color: {t['primary']}; background: transparent; }}
/* New Chat anchored at the bottom: the sidebar content becomes a full-height flex column. */
[data-testid="stSidebarContent"] {{ display: flex; flex-direction: column; }}
[data-testid="stSidebarUserContent"] {{ flex: 1 1 auto; min-height: 0; display: flex; flex-direction: column; padding-bottom: 0 !important; }}
[data-testid="stSidebarUserContent"] > div {{ flex: 1 0 auto; display: flex; flex-direction: column; }}
[data-testid="stSidebarUserContent"] > div > [data-testid="stVerticalBlock"] {{ flex: 1 0 auto; }}
[data-testid="stLayoutWrapper"]:has(> .st-key-newchat) {{ margin-top: auto; position: sticky; bottom: 0; z-index: 2; }}
.st-key-newchat {{ background: {t['sidebar_bg']}; padding: 10px 0 12px 0; border-top: 1px solid {t['border']}; }}
.st-key-newchat button {{ width: 100%; }}
.pp-empty-list {{ font-size: 12px; color: {t['text_muted']}; padding: 2px 8px 6px 11px; }}

/* ---------- workspace ---------- */
.block-container, [data-testid="stMainBlockContainer"] {{ max-width: {t['content_w']}px; padding-top: {h + 12}px !important;
  padding-bottom: 24px; padding-left: 24px !important; padding-right: 24px !important; }}
.st-key-context {{ border-bottom: 1px solid {t['border']}; padding: 0 0 8px 0; margin-bottom: 4px; }}
.st-key-context p {{ font-size: 12px !important; color: {t['text_muted']}; margin: 0; }}
.st-key-welcome {{ padding: 48px 0 8px 0; }}
.st-key-welcome h3 {{ font-size: 22px; font-weight: 600; color: {t['text']}; }}
[class*="st-key-sug_"] button {{ border: 1px solid {t['border']}; border-radius: 4px; background: #fff; font-size: 13px; }}
[class*="st-key-sug_"] button:hover {{ border-color: {t['primary']}; color: {t['primary']}; }}
[data-testid="stChatMessage"] {{ background: transparent !important; padding: 4px 0; gap: 0; }}
[class*="st-key-turnu_"] [data-testid="stChatMessage"] {{ flex-direction: row-reverse; }}
[class*="st-key-turnu_"] [data-testid="stChatMessageAvatarUser"],
[class*="st-key-turnu_"] [data-testid="stChatMessageAvatarCustom"],
[class*="st-key-turna_"] [data-testid="stChatMessageAvatarAssistant"],
[class*="st-key-turna_"] [data-testid="stChatMessageAvatarCustom"] {{ display: none; }}
[class*="st-key-turnu_"] [data-testid="stChatMessageContent"] {{ flex: 0 1 auto; max-width: 70%; background: {t['sidebar_bg']};
  border: 1px solid {t['border']}; border-radius: 6px; padding: 8px 14px; margin-left: auto !important;
  margin-right: 0 !important; }}
[class*="st-key-turna_"] [data-testid="stChatMessageContent"] {{ padding-left: 0; }}
[class*="st-key-turna_"] {{ margin-bottom: 18px; }}
.pp-msg-head {{ font-size: 14px; }}
[class*="st-key-decision_"] {{ border-left: 4px solid {t['border']}; padding: 6px 0 6px 14px; }}
.st-key-decision_ALLOWED {{ border-left-color: {t['ok']}; }}
.st-key-decision_APPROVAL_REQUIRED {{ border-left-color: {t['warn']}; }}
.st-key-decision_BLOCKED {{ border-left-color: {t['bad']}; }}
[class*="st-key-steps_"] [data-testid="stMarkdownContainer"] p {{ margin-bottom: 2px; }}
[class*="st-key-steps_"] [data-testid="stVerticalBlock"] {{ gap: 6px; }}
[data-testid="stMetric"] {{ background: {t['sidebar_bg']}; border: 1px solid {t['border']}; border-radius: 4px; padding: 6px 10px; }}
[data-testid="stMetricValue"] {{ font-size: 20px !important; }}
[data-testid="stMetricLabel"] p {{ font-size: 12px !important; color: {t['text_muted']}; }}
[data-testid="stTable"] table {{ font-size: 13px; }}
[data-testid="stExpander"] details {{ border-color: {t['border']}; border-radius: 4px; }}
[class*="st-key-turna_"] [data-testid="stExpander"] summary {{ padding: 6px 12px; min-height: 0; }}
[class*="st-key-turna_"] [data-testid="stExpander"] summary p {{ font-size: 13px; }}
[class*="st-key-turna_"] [data-testid="stVerticalBlock"] {{ gap: 8px; }}
[data-testid="stAlert"] {{ border-radius: 4px; padding: 8px 12px; }}
[class*="st-key-src_"] [data-testid="stButtonGroup"] button {{ min-height: 24px; padding: 0 8px; font-size: 12px; border-radius: 4px; }}
[class*="st-key-srcrow_"] {{ align-items: center; gap: 6px !important; }}
[class*="st-key-srcrow_"] p {{ font-size: 12px; margin: 0; }}
[class*="st-key-evidence_"] {{ border: 1px solid {t['border']}; border-left: 3px solid {t['primary']}; border-radius: 4px;
  padding: 8px 12px; background: #FAFBFC; }}
[class*="st-key-actions_"] {{ gap: 2px !important; }}
[class*="st-key-actions_"] button {{ border: none; background: transparent; color: {t['text_muted']}; min-height: 28px;
  height: 28px; padding: 0 6px; }}
[class*="st-key-actions_"] button:hover {{ color: {t['primary']}; background: {t['hover_bg']}; }}
[class*="st-key-actions_"] [data-testid="stPopover"] button {{ border: none; }}
.st-key-notice {{ margin: 4px 0 12px 0; }}

/* ---------- bottom area: helper menu, composer, footer ---------- */
[data-testid="stBottom"] > div, [data-testid="stBottomBlockContainer"] {{ background: {t['surface']}; }}
[data-testid="stBottomBlockContainer"] {{ max-width: {t['content_w']}px; padding: 8px 24px 4px 24px !important; }}
.st-key-composer {{ border: 1px solid {t['border']}; border-radius: 6px; background: #fff; padding: 4px 6px;
  flex-wrap: nowrap !important; align-items: center; gap: 4px !important; }}
.st-key-composer:focus-within {{ border-color: {t['primary']}; }}
.st-key-composer [data-testid="stChatInput"] {{ flex: 1 1 auto; }}
.st-key-composer [data-testid="stChatInput"] > div {{ border: none !important; background: transparent !important; box-shadow: none !important; }}
.st-key-composer textarea {{ font-size: 14px; }}
.st-key-plus button {{ border: none; background: transparent; color: {t['text_muted']}; width: 36px; height: 36px;
  min-height: 36px; padding: 0; border-radius: 4px; }}
.st-key-plus button:hover, .st-key-plus_on button {{ color: {t['primary']}; background: {t['selected_bg']}; }}
.st-key-plus_on button {{ border: none; width: 36px; height: 36px; min-height: 36px; padding: 0; border-radius: 4px; }}
.st-key-helper {{ border: 1px solid {t['border']}; border-radius: 6px; background: #fff; margin-bottom: 8px;
  box-shadow: 0 2px 8px rgba(0,0,0,.08); padding: 0; overflow: hidden; }}
.st-key-helper [data-testid="stHorizontalBlock"] {{ gap: 0; }}
.st-key-helper [data-testid="stColumn"]:first-child {{ background: {t['sidebar_bg']}; border-right: 1px solid {t['border']}; }}
.st-key-helper_left {{ padding: 10px; height: 320px; }}
.st-key-helper_right {{ padding: 10px 16px 12px 16px; height: 320px; max-height: 320px; overflow-y: auto; flex-wrap: nowrap; }}
.st-key-helper_list {{ overflow-y: auto; max-height: 220px; flex-wrap: nowrap; }}
.st-key-helper_title {{ justify-content: space-between; }}
.st-key-helper_left h6, .st-key-helper_left .pp-h {{ font-size: 12px; font-weight: 600; color: {t['text_muted']}; margin: 6px 0 2px 2px; }}
[class*="st-key-cmd_"] button, [class*="st-key-cmdsel_"] button {{ width: 100%; justify-content: flex-start; text-align: left;
  border: none; border-left: 3px solid transparent; border-radius: 0 4px 4px 0; background: transparent; padding: 4px 8px; }}
[class*="st-key-cmd_"] button > div, [class*="st-key-cmdsel_"] button > div {{ justify-content: flex-start; }}
[class*="st-key-cmd_"] button p, [class*="st-key-cmdsel_"] button p {{ text-align: left; font-size: 13px; line-height: 1.35; }}
[class*="st-key-cmd_"] button:hover {{ background: {t['hover_bg']}; }}
[class*="st-key-cmdsel_"] button {{ background: {t['selected_bg']}; border-left-color: {t['primary']}; }}
.st-key-helper_right h4 {{ font-size: 16px; margin: 0; color: {t['text']}; }}
.st-key-helper_right .pp-h {{ font-size: 12px; font-weight: 600; color: {t['text']}; margin: 8px 0 0 0; text-transform: uppercase; letter-spacing: .3px; }}
[class*="st-key-ex-"] button {{ border: none; background: transparent; color: {t['primary']}; padding: 0 2px; min-height: 24px;
  justify-content: flex-start; text-align: left; }}
[class*="st-key-ex-"] button > div {{ justify-content: flex-start; }}
[class*="st-key-ex-"] button p {{ font-size: 13px; text-align: left; }}
[class*="st-key-ex-"] button:hover {{ text-decoration: underline; background: transparent; }}
.st-key-helper_close button {{ border: none; background: transparent; color: {t['text_muted']}; min-height: 28px; height: 28px; }}
.st-key-footer {{ gap: 4px !important; align-items: center; flex-wrap: wrap; padding: 2px 0 0 0; min-height: 32px; }}
.st-key-footer p {{ font-size: 11px !important; color: {t['text_muted']}; margin: 0; }}
.st-key-footer button {{ font-size: 11px; color: {t['text_muted']}; min-height: 22px; height: 22px; padding: 0 6px; border: none; background: transparent; }}
.st-key-footer button p {{ font-size: 11px !important; }}
.st-key-footer button:hover {{ color: {t['primary']}; text-decoration: underline; }}

/* ---------- primary buttons ---------- */
button[kind="primary"], button[data-testid="stBaseButton-primary"], button[data-testid="stBaseButton-primaryFormSubmit"] {{
  background: {t['primary']}; border-color: {t['primary']}; color: #fff; border-radius: 4px; }}
button[kind="primary"]:hover, button[data-testid="stBaseButton-primary"]:hover {{ background: {t['primary_hover']}; border-color: {t['primary_hover']}; }}

/* ---------- responsive ---------- */
@media (max-width: 1200px) {{
  section[data-testid="stSidebar"] {{ width: 248px !important; min-width: 248px !important; max-width: 248px !important; }}
  .pp-proto {{ display: none; }}
}}
</style>"""
