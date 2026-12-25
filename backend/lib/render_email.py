"""HTML email renderer for the daily briefing (table layout, inline CSS, G1-G4 clean)."""

import os
from html import escape


def _app_url() -> str:
    return (os.environ.get("APP_URL") or "https://briefstream.app").rstrip("/")


URGENCY_BG = {"breaking": "#FEF2F2", "significant": "#F0FDF4", "background": "#F8FAFC"}
URGENCY_FG = {"breaking": "#991B1B", "significant": "#166534", "background": "#334155"}


def render_briefing_email(briefing: dict, stories: list[dict]) -> str:
    app = _app_url()
    rows = []
    for s in stories:
        a = s["article"]
        track = f"{app}/api/track/click/{briefing['id']}/{a['id']}"
        urgency = a.get("urgency") or "background"
        rows.append(f"""
        <tr><td style="padding:22px 0;border-bottom:1px solid #E5E2D8;">
          <p style="margin:0 0 8px;font-family:Arial,sans-serif;font-size:12px;color:#575E66;">
            <span style="background:{URGENCY_BG.get(urgency, '#F8FAFC')};color:{URGENCY_FG.get(urgency, '#334155')};padding:2px 8px;border-radius:3px;font-size:11px;letter-spacing:0.05em;text-transform:uppercase;">{escape(urgency)}</span>
            &nbsp; {escape(a.get('topic_label') or '')} &middot; {escape(a['source'])} &middot; {a.get('read_time_min', 2)} min read
          </p>
          <h3 style="margin:0 0 8px;font-family:Georgia,serif;font-size:20px;line-height:1.3;color:#141618;">
            <a href="{track}" style="color:#141618;text-decoration:none;">{escape(a['title'])}</a>
          </h3>
          <p style="margin:0 0 10px;font-family:Arial,sans-serif;font-size:15px;line-height:1.6;color:#2E3338;">{escape(a.get('summary') or '')}</p>
          <p style="margin:0 0 14px;padding:10px 14px;background:#F4F1EA;border-left:3px solid #C84B31;font-family:Arial,sans-serif;font-size:13px;font-style:italic;color:#1E2226;">Why this matters for you: {escape(s.get('why') or '')}</p>
          <a href="{track}" style="font-family:Arial,sans-serif;font-size:14px;color:#C84B31;text-decoration:none;font-weight:bold;">Read the full story &#8599;</a>
        </td></tr>""")

    open_pixel = f"<img src=\"{app}/api/track/open/{briefing['id']}.gif\" width=\"1\" height=\"1\" alt=\"\" style=\"display:none;\" />"
    return f"""<!doctype html><html><body style="margin:0;padding:0;background:#FAFAF7;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#FAFAF7;">
    <tr><td align="center" style="padding:28px 16px;">
      <table role="presentation" width="620" cellpadding="0" cellspacing="0" style="max-width:620px;width:100%;background:#FFFFFF;border:1px solid #E5E2D8;border-radius:6px;">
        <tr><td style="padding:26px 32px 10px 32px;border-bottom:3px solid #C84B31;">
          <p style="margin:0;font-family:Arial,sans-serif;font-size:12px;letter-spacing:0.12em;text-transform:uppercase;color:#C84B31;font-weight:bold;">BriefStream</p>
          <h1 style="margin:6px 0 4px;font-family:Georgia,serif;font-size:26px;color:#141618;">{escape(briefing['subject'])}</h1>
          <p style="margin:0;font-family:Arial,sans-serif;font-size:13px;color:#575E66;">Your personalised briefing &middot; {escape(briefing['date'])}</p>
        </td></tr>
        {''.join(rows)}
        <tr><td style="padding:24px 32px;">
          <p style="margin:0;font-family:Arial,sans-serif;font-size:12px;color:#8B95A2;line-height:1.6;">
            Curated for you by BriefStream from thousands of sources, scored and summarised by AI.<br/>
            <a href="{app}/settings" style="color:#8B95A2;">Manage your interests</a>
          </p>
        </td></tr>
      </table>
      <p style="font-family:Arial,sans-serif;font-size:11px;color:#A1A8B2;margin-top:16px;">Sent by BriefStream. We never ask for your password or card details by email.</p>
    </td></tr>
  </table>
  {open_pixel}
</body></html>"""
