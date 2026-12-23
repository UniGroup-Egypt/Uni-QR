"""Design script for the studio: the iQIBLA Egypt links page.

For a new design, copy this file, change the data below and keep build(). Contract: contracts/design-script.md
"""
import base64
import html

SLUG = "iqibla"  # suggested name in the link: /d/iqibla/
NAME = ("iQIBLA", "Egypt")
TAGLINE = "التكنولوجيا من أجل الإيمان"
DESCRIPTION = "الموقع الرسمي وصفحات iQIBLA Egypt على واتساب وفيسبوك وإنستجرام وتيك توك."
BACKGROUND, PANEL, ACCENT, ACCENT_LIGHT = "#101011", "#1a1a1c", "#e0ac3e", "#f4dc97"

# (icon, title, small line, link)
LINKS = [
    ("web", "الموقع الرسمي", "eg.iqibla.com", "https://eg.iqibla.com/"),
    ("whatsapp", "واتساب", "+20 101 615 1502", "https://wa.me/201016151502"),
    ("facebook", "فيسبوك", "IQibla Egypt", "https://www.facebook.com/profile.php?id=61595138271760"),
    ("instagram", "إنستجرام", "@iqiblaegypt", "https://www.instagram.com/iqiblaegypt/"),
    ("tiktok", "تيك توك", "@iqiblaegypt", "https://www.tiktok.com/@iqiblaegypt"),
]

# Icon colour and drawing for each kind of link.
COLORS = {
    "web": "linear-gradient(135deg, var(--light), var(--accent))",
    "whatsapp": "#25d366",
    "facebook": "#1877f2",
    "instagram": "linear-gradient(45deg, #f09433, #dc2743 45%, #bc1888 70%, #6a3ab8)",
    "tiktok": "#000",
}
ICONS = {
    'web':
        '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9.5"/><path d="M2.5 12h19M12 2.5c2.6 2.6 3.9 5.8 3.9 9.5S14.6 18.9 12 21.5C9.4 18.9 8.1 15.7 8.1 12S9.4 5.1 12 2.5z"/></svg>',
    'whatsapp':
        '<svg viewBox="0 0 24 24"><path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413Z"/></svg>',
    'facebook':
        '<svg viewBox="0 0 24 24"><path d="M9.101 23.691v-7.98H6.627v-3.667h2.474v-1.58c0-4.085 1.848-5.978 5.858-5.978.401 0 .955.042 1.468.103a8.68 8.68 0 0 1 1.141.195v3.325a8.623 8.623 0 0 0-.653-.036 26.805 26.805 0 0 0-.733-.009c-.707 0-1.259.096-1.675.309a1.686 1.686 0 0 0-.679.622c-.258.42-.374.995-.374 1.752v1.297h3.919l-.386 2.103-.287 1.564h-3.246v8.245C19.396 23.238 24 18.179 24 12.044c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.628 3.874 10.35 9.101 11.647Z"/></svg>',
    'instagram':
        '<svg viewBox="0 0 24 24"><path d="M7.0301.084c-1.2768.0602-2.1487.264-2.911.5634-.7888.3075-1.4575.72-2.1228 1.3877-.6652.6677-1.075 1.3368-1.3802 2.127-.2954.7638-.4956 1.6365-.552 2.914-.0564 1.2775-.0689 1.6882-.0626 4.947.0062 3.2586.0206 3.6671.0825 4.9473.061 1.2765.264 2.1482.5635 2.9107.308.7889.72 1.4573 1.388 2.1228.6679.6655 1.3365 1.0743 2.1285 1.38.7632.295 1.6361.4961 2.9134.552 1.2773.056 1.6884.069 4.9462.0627 3.2578-.0062 3.668-.0207 4.9478-.0814 1.28-.0607 2.147-.2652 2.9098-.5633.7889-.3086 1.4578-.72 2.1228-1.3881.665-.6682 1.0745-1.3378 1.3795-2.1284.2957-.7632.4966-1.636.552-2.9124.056-1.2809.0692-1.6898.063-4.948-.0063-3.2583-.021-3.6668-.0817-4.9465-.0607-1.2797-.264-2.1487-.5633-2.9117-.3084-.7889-.72-1.4568-1.3876-2.1228C21.2982 1.33 20.628.9208 19.8378.6165 19.074.321 18.2017.1197 16.9244.0645 15.6471.0093 15.236-.005 11.977.0014 8.718.0076 8.31.0215 7.0301.0839m.1402 21.6932c-1.17-.0509-1.8053-.2453-2.2287-.408-.5606-.216-.96-.4771-1.3819-.895-.422-.4178-.6811-.8186-.9-1.378-.1644-.4234-.3624-1.058-.4171-2.228-.0595-1.2645-.072-1.6442-.079-4.848-.007-3.2037.0053-3.583.0607-4.848.05-1.169.2456-1.805.408-2.2282.216-.5613.4762-.96.895-1.3816.4188-.4217.8184-.6814 1.3783-.9003.423-.1651 1.0575-.3614 2.227-.4171 1.2655-.06 1.6447-.072 4.848-.079 3.2033-.007 3.5835.005 4.8495.0608 1.169.0508 1.8053.2445 2.228.408.5608.216.96.4754 1.3816.895.4217.4194.6816.8176.9005 1.3787.1653.4217.3617 1.056.4169 2.2263.0602 1.2655.0739 1.645.0796 4.848.0058 3.203-.0055 3.5834-.061 4.848-.051 1.17-.245 1.8055-.408 2.2294-.216.5604-.4763.96-.8954 1.3814-.419.4215-.8181.6811-1.3783.9-.4224.1649-1.0577.3617-2.2262.4174-1.2656.0595-1.6448.072-4.8493.079-3.2045.007-3.5825-.006-4.848-.0608M16.953 5.5864A1.44 1.44 0 1 0 18.39 4.144a1.44 1.44 0 0 0-1.437 1.4424M5.8385 12.012c.0067 3.4032 2.7706 6.1557 6.173 6.1493 3.4026-.0065 6.157-2.7701 6.1506-6.1733-.0065-3.4032-2.771-6.1565-6.174-6.1498-3.403.0067-6.156 2.771-6.1496 6.1738M8 12.0077a4 4 0 1 1 4.008 3.9921A3.9996 3.9996 0 0 1 8 12.0077"/></svg>',
    'tiktok':
        '<svg viewBox="0 0 24 24"><path d="M12.525.02c1.31-.02 2.61-.01 3.91-.02.08 1.53.63 3.09 1.75 4.17 1.12 1.11 2.7 1.62 4.24 1.79v4.03c-1.44-.05-2.89-.35-4.2-.97-.57-.26-1.1-.59-1.62-.93-.01 2.92.01 5.84-.02 8.75-.08 1.4-.54 2.79-1.35 3.94-1.31 1.92-3.58 3.17-5.91 3.21-1.43.08-2.86-.31-4.08-1.03-2.02-1.19-3.44-3.37-3.65-5.71-.02-.5-.03-1-.01-1.49.18-1.9 1.12-3.72 2.58-4.96 1.66-1.44 3.98-2.13 6.15-1.72.02 1.48-.04 2.96-.04 4.44-.99-.32-2.15-.23-3.02.37-.63.41-1.11 1.04-1.36 1.75-.21.51-.15 1.07-.14 1.61.24 1.64 1.82 3.02 3.5 2.87 1.12-.01 2.19-.66 2.77-1.61.19-.33.4-.67.41-1.06.1-1.79.06-3.57.07-5.36.01-4.03-.01-8.05.02-12.07z"/></svg>',
}

LOGO = (
    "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"
)

# str.format template: CSS and JavaScript braces are doubled.
PAGE = """<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<title>{title} | كل روابطنا</title>
<meta name="description" content="{description}">
<meta name="theme-color" content="{background}">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{description}">
<link rel="icon" type="image/png" href="logo.png">
<link href="https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700;800&display=swap" rel="stylesheet">
<style>
:root {{ --bg: {background}; --panel: {panel}; --accent: {accent}; --light: {light}; --line: {accent}38; --text: #f7f3ea; --muted: #b4ada0; }}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{ font-family: 'Cairo', system-ui, 'Segoe UI', Tahoma, sans-serif; color: var(--text); min-height: 100vh; min-height: 100dvh;
  background: radial-gradient(120% 55% at 50% 0%, {accent}2b, transparent 70%), var(--bg);
  display: flex; justify-content: center; align-items: center; padding: 28px 18px calc(28px + env(safe-area-inset-bottom)); }}
main {{ width: 100%; max-width: 420px; }}
header {{ text-align: center; margin-bottom: 26px; }}
header img {{ display: block; width: 96px; height: 96px; margin: 0 auto 12px; }}
h1 {{ font-size: 1.9rem; font-weight: 800; line-height: 1.3; }}
h1 span {{ color: var(--accent); }}
header p {{ color: var(--muted); }}
nav {{ display: grid; gap: 12px; }}
.link {{ display: flex; align-items: center; gap: 14px; min-height: 74px; padding: 12px 14px; border-radius: 18px;
  background: var(--panel); border: 1px solid var(--line); color: var(--text); text-decoration: none; }}
.link:hover {{ border-color: var(--accent); }}
.link:active {{ transform: scale(0.98); }}
.icon {{ flex: none; width: 48px; height: 48px; border-radius: 14px; display: grid; place-items: center; color: #fff; }}
.icon svg {{ width: 25px; height: 25px; fill: currentColor; }}
.web .icon {{ color: #191307; }}
.web .icon svg {{ fill: none; stroke: currentColor; stroke-width: 1.8; }}
.tiktok .icon {{ box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.18); }}
.label {{ flex: 1; min-width: 0; line-height: 1.45; }}
.label b {{ display: block; font-size: 1.08rem; }}
.label small {{ display: block; direction: ltr; text-align: right; color: var(--muted); font-size: 0.86rem; }}
.go {{ flex: none; width: 20px; height: 20px; fill: none; stroke: var(--accent); stroke-width: 2.4; }}
a:focus-visible, button:focus-visible {{ outline: 3px solid var(--light); outline-offset: 3px; }}
button {{ display: block; width: 100%; margin-top: 22px; min-height: 48px; font: inherit; font-weight: 700;
  color: var(--light); background: transparent; border: 1px solid var(--line); border-radius: 14px; cursor: pointer; }}
</style>
</head>
<body>
<main>
<header>
<img src="logo.png" alt="" width="96" height="96">
<h1 dir="ltr">{first} <span>{second}</span></h1>
<p>{tagline}</p>
</header>
<nav aria-label="الروابط">
{links}
</nav>
<button type="button" id="share">مشاركة الصفحة</button>
</main>
<script>
const share = document.getElementById("share");
share.addEventListener("click", async () => {{
  const url = location.href.split(/[?#]/)[0];
  if (navigator.share) {{
    try {{ await navigator.share({{ title: document.title, url }}); return; }}
    catch (error) {{ if (error.name === "AbortError") return; /* the visitor closed the sheet */ }}
  }}
  try {{ await navigator.clipboard.writeText(url); share.textContent = "تم نسخ الرابط"; }}
  catch {{ prompt("انسخ الرابط", url); }}
}});
</script>
</body>
</html>
"""


def card(icon, title, small, url):
    return (
        f'<a class="link {icon}" href="{html.escape(url)}">'
        f'<span class="icon" aria-hidden="true" style="background:{COLORS[icon]}">{ICONS[icon]}</span>'
        f'<span class="label"><b>{html.escape(title)}</b><small>{html.escape(small)}</small></span>'
        '<svg class="go" viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg></a>'
    )


def build():
    """Return the files of the page. index.html is required; qr-logo.png goes in the middle of the QR code."""
    logo = base64.b64decode(LOGO)
    page = PAGE.format(
        title=html.escape(" ".join(NAME)), first=html.escape(NAME[0]), second=html.escape(NAME[1]),
        tagline=html.escape(TAGLINE), description=html.escape(DESCRIPTION), background=BACKGROUND,
        panel=PANEL, accent=ACCENT, light=ACCENT_LIGHT, links="\n".join(card(*link) for link in LINKS),
    )
    return {"index.html": page, "logo.png": logo, "qr-logo.png": logo}
