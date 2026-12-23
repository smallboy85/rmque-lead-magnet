#!/usr/bin/env python
"""build_ebook.py — Design + assemble "The Front Office Tandem" lead-magnet ebook.

Pure-Python, no browser, no new dependencies:
  * PIL designs each A4 page (cosmic brand bg, pink Sofia / gold Johnny,
    agent-avatar.png) into an in-memory JPEG.
  * A minimal, self-contained PDF writer embeds those JPEGs as DCTDecode
    image XObjects (one per page) -> a real, openable multi-page PDF.

Run:  ~/RM-Que-AI-AutoBot/.venv/bin/python ~/rmque-lead-magnet/build_ebook.py
Out:  ~/rmque-lead-magnet/public/ebook.pdf
Validate with pypdf (already in the venv) at the end.

Guardrails baked into the copy: no fake testimonials, no invented bundle
pricing (Sofia's proven per-agent tiers only), no WhatsApp claim (channels
are what's live today).
"""
import os
import io
import struct

from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ASSET_DIR = os.path.join(HERE, "public")
AVATAR = os.path.expanduser("~/rmque-agents-website/agent-avatar.png")
LOGO = os.path.expanduser("~/rmque-agents-website/logo.jpg")
OUT_PDF = os.path.join(ASSET_DIR, "ebook.pdf")

# ── A4 in points; render at ~150 dpi pixel size, embed as JPEG ───────────────
PAGE_W, PAGE_H = 595.28, 841.89
RW, RH = 1240, 1754  # render pixels (A4 aspect)

# ── brand palette (mirrors the agents-site creative system) ─────────────────
BG_TOP = (8, 16, 32)
BG_BOT = (5, 8, 14)
WHITE = (238, 245, 252)
SUB = (199, 215, 230)
MUTED = (159, 182, 201)
CYAN = (124, 228, 255)
CYAN_RAW = (68, 204, 255)
GOLD = (255, 215, 0)
GOLD2 = (255, 179, 71)
VIOLET = (155, 135, 255)
VIOLET_RAW = (123, 92, 255)
GREEN = (74, 222, 128)
LINE = (36, 52, 74)
PANEL = (15, 23, 34)
PINK = (255, 77, 166)      # Sofia
PINK_LIGHT = (255, 143, 196)

# ── fonts ────────────────────────────────────────────────────────────────────
HN = "/System/Library/Fonts/HelveticaNeue.ttc"
_IDX = {"regular": 0, "bold": 1, "cond_black": 9, "medium": 10}

def F(size, weight="regular"):
    return ImageFont.truetype(HN, max(1, int(size)), index=_IDX[weight])


# ── minimal multi-page JPEG-PDF writer (no dependencies) ─────────────────────
def write_jpeg_pdf(jpeg_paths, out_path):
    """Build a valid PDF where each page is one full-bleed JPEG."""
    n = len(jpeg_paths)
    jpegs = [open(p, "rb").read() for p in jpeg_paths]

    objects = []  # (num, bytes)
    total = 2 + n * 3

    def page_num(i):
        return 3 + i * 3

    def xobj_num(i):
        return 4 + i * 3

    def content_num(i):
        return 5 + i * 3

    # obj 1: catalog
    objects.append((1, b"<< /Type /Catalog /Pages 2 0 R >>"))
    # obj 2: pages
    kids = " ".join(f"{page_num(i)} 0 R" for i in range(n))
    objects.append((2, f"<< /Type /Pages /Kids [{kids}] /Count {n} >>".encode()))

    for i in range(n):
        data = jpegs[i]
        pw, ph = RW, RH
        # image xobject
        img = (
            f"<< /Type /XObject /Subtype /Image /Width {pw} /Height {ph} "
            f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode "
            f"/Length {len(data)} >>\nstream\n".encode()
            + data
            + b"\nendstream"
        )
        objects.append((xobj_num(i), img))
        # content stream (scale image onto A4)
        stream = f"q {PAGE_W:.2f} 0 0 {PAGE_H:.2f} 0 0 cm /Im0 Do Q".encode()
        content = (
            f"<< /Length {len(stream)} >>\nstream\n".encode()
            + stream
            + b"\nendstream"
        )
        objects.append((content_num(i), content))
        # page dict
        page = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W:.2f} {PAGE_H:.2f}] "
            f"/Resources << /XObject << /Im0 {xobj_num(i)} 0 R >> >> "
            f"/Contents {content_num(i)} 0 R >>".encode()
        )
        objects.append((page_num(i), page))

    # order objects by number, track byte offsets
    ordered = sorted(objects, key=lambda t: t[0])
    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n")
    offsets = {}
    for num, body in ordered:
        offsets[num] = buf.tell()
        buf.write(f"{num} 0 obj\n".encode())
        buf.write(body)
        buf.write(b"\nendobj\n")

    xref_pos = buf.tell()
    buf.write(b"xref\n")
    buf.write(f"0 {total + 1}\n".encode())
    buf.write(b"0000000000 65535 f \n")
    for num in range(1, total + 1):
        off = offsets.get(num, 0)
        buf.write(f"{off:010d} 00000 n \n".encode())
    buf.write(b"trailer\n")
    buf.write(f"<< /Size {total + 1} /Root 1 0 R >>\n".encode())
    buf.write(b"startxref\n")
    buf.write(f"{xref_pos}\n".encode())
    buf.write(b"%%EOF\n")
    with open(out_path, "wb") as fh:
        fh.write(buf.getvalue())
    return out_path


# ── page construction helpers ────────────────────────────────────────────────
MX = 110          # side margin
CW = RW - 2 * MX  # content width
GLOW_CACHE = {}


def _glow(im, cx, cy, radius, rgb, alpha):
    layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse([cx - radius, cy - radius, cx + radius, cy + radius],
              fill=rgb + (alpha,))
    layer = layer.filter(ImageFilter.GaussianBlur(radius * 0.7))
    im.alpha_composite(layer)


def new_page():
    base = Image.new("RGB", (RW, RH))
    px = base.load()
    for y in range(RH):
        t = y / (RH - 1)
        px[0, y] = tuple(int(a + (b - a) * t) for a, b in zip(BG_TOP, BG_BOT))
    im = base.resize((RW, RH)).convert("RGBA")
    _glow(im, int(RW * 0.82), int(RH * 0.06), 620, CYAN_RAW, 34)
    _glow(im, int(RW * 0.08), int(RH * 0.96), 620, VIOLET_RAW, 38)
    return im


def header(im, tag):
    d = ImageDraw.Draw(im)
    d.text((MX, 96), "RM QUE  ·  AI AUTOBOTS", font=F(20, "medium"), fill=MUTED)
    # tag chip
    tf = F(18, "bold")
    tw = d.textlength(tag, font=tf)
    cx, cy = RW - MX - int(tw / 2) - 18, 96
    d.rounded_rectangle([RW - MX - int(tw) - 40, 82, RW - MX, 114],
                        radius=16, outline=LINE, width=2)
    d.text((RW - MX - int(tw) - 22, 86), tag, font=tf, fill=CYAN)
    d.line([MX, 150, RW - MX, 150], fill=LINE, width=2)


def footer(im, pageno, total):
    d = ImageDraw.Draw(im)
    d.line([MX, RH - 96, RW - MX, RH - 96], fill=LINE, width=2)
    d.text((MX, RH - 74), "The Front Office Tandem — A Free Guide", font=F(16), fill=MUTED)
    d.text((RW - MX - d.textlength(f"{pageno} / {total}", font=F(16, "medium")), RH - 74),
           f"{pageno} / {total}", font=F(16, "medium"), fill=MUTED)


def wrap(text, font, maxw, d):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if not cur or d.textlength(t, font=font) <= maxw:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def para(d, x, y, text, size=26, color=SUB, lead=42, weight="regular",
         maxw=None, align="left"):
    """Draw wrapped paragraph; return new y."""
    maxw = maxw or CW
    font = F(size, weight)
    lines = wrap(text, font, maxw, d)
    for ln in lines:
        d.text((x, y), ln, font=font, fill=color)
        y += lead
    return y + 14


def heading(d, x, y, text, size=46, color=WHITE, weight="bold"):
    f = F(size, weight)
    d.text((x, y), text, font=f, fill=color)
    return y + size + 18


def accent_rule(d, x, y, w, color=CYAN):
    d.line([x, y, x + w, y], fill=color, width=5)


def callout(d, x, y, w, h, title, body, accent, bg=PANEL, title_color=WHITE):
    d.rounded_rectangle([x, y, x + w, y + h], radius=20, fill=bg,
                        outline=accent, width=2)
    d.line([x + 8, y + 16, x + 8, y + h - 16], fill=accent, width=6)
    yy = y + 26
    if title:
        yy = para(d, x + 34, yy, title, size=24, color=accent, lead=34,
                  weight="bold", maxw=w - 70)
    yy = para(d, x + 34, yy, body, size=22, color=SUB, lead=34, maxw=w - 70,
              weight="regular")
    return y + h


def bullet(d, x, y, label, sub, color, w=CW):
    d.ellipse([x, y + 12, x + 16, y + 28], fill=color)
    d.text((x + 34, y), label, font=F(26, "bold"), fill=WHITE)
    d.text((x + 34, y + 32), sub, font=F(20), fill=MUTED)
    return y + 88


def avatar_tile(im, x, y, size, ring):
    """Draw agent-avatar.png inside a colored ring at (x,y)."""
    a = Image.open(AVATAR).convert("RGBA")
    pad = int(size * 0.14)
    a = a.resize((size - 2 * pad, size - 2 * pad), Image.LANCZOS)
    disc = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    dd = ImageDraw.Draw(disc)
    dd.ellipse([0, 0, size - 1, size - 1], fill=(15, 23, 34, 235),
               outline=ring, width=6)
    off = (size - a.size[0]) // 2
    disc.alpha_composite(a, (off, off))
    im.alpha_composite(disc, (x, y))


def flow(d, x, y, steps, w, accent=CYAN, step_h=64, gap=22):
    """Vertical step chain: numbered chip + label, arrow to next."""
    yy = y
    for i, (label, sub) in enumerate(steps):
        d.rounded_rectangle([x, yy, x + w, yy + step_h], radius=14,
                            fill=(15, 23, 34, 235), outline=LINE, width=2)
        d.ellipse([x + 16, yy + 18, x + 38, yy + 40], fill=accent)
        d.text((x + 32, yy + 21), str(i + 1), font=F(16, "bold"),
               fill=(8, 16, 32))
        d.text((x + 54, yy + 8), label, font=F(22, "bold"), fill=WHITE)
        d.text((x + 54, yy + 34), sub, font=F(16), fill=MUTED)
        yy += step_h
        if i < len(steps) - 1:
            ax = x + w // 2
            d.line([ax, yy + 2, ax, yy + gap - 6], fill=accent, width=3)
            d.polygon([ax - 8, yy + gap - 8, ax + 8, yy + gap - 8,
                       ax, yy + gap + 4], fill=accent)
            yy += gap
    return yy


def draw_arrow(d, x, y, length, color, head=12):
    """Horizontal line with a chevron head at the right end."""
    d.line([x, y, x + length, y], fill=color, width=4)
    d.polygon([x + length - head, y - head, x + length, y,
               x + length - head, y + head], fill=color)


def hflow(d, y, items, total_w, accent, chip_h=58, gap=30):
    """Horizontal chip chain with hand-drawn arrows. Centered in total_w."""
    n = len(items)
    cw = (total_w - gap * (n - 1)) // n
    x0 = (RW - total_w) // 2
    d0 = d
    for i, label in enumerate(items):
        cx = x0 + i * (cw + gap)
        d0.rounded_rectangle([cx, y, cx + cw, y + chip_h], radius=14,
                             fill=(15, 23, 34, 235), outline=LINE, width=2)
        f = F(19, "bold")
        d0.text((cx + (cw - d0.textlength(label, font=f)) / 2, y + chip_h // 2 - 12),
                label, font=f, fill=WHITE)
        if i < n - 1:
            draw_arrow(d0, cx + cw + 6, y + chip_h // 2, gap - 12, accent)
    return y + chip_h


def _center(d, y, text, size, color, weight="regular"):
    f = F(size, weight)
    d.text(((RW - d.textlength(text, font=f)) / 2, y), text, font=f, fill=color)


# ── PAGE 1 · cover ───────────────────────────────────────────────────────────
def p_cover(total):
    im = new_page()
    d = ImageDraw.Draw(im)
    _center(d, 150, "RM QUE   ·   AI AUTOBOTS", 22, MUTED, "medium")
    _center(d, 190, "A FREE GUIDE", 20, CYAN, "bold")
    # duo avatars
    av = 190
    avatar_tile(im, RW // 2 - av - 40, 470, av, PINK)
    avatar_tile(im, RW // 2 + 40, 470, av, GOLD)
    d.text((RW // 2 - 24, 470 + 120), "+", font=F(48, "bold"), fill=WHITE)
    _center(d, 700, "SOFIA  +  JOHNNY", 22, MUTED, "medium")
    # title
    _center(d, 800, "The Front Office", 96, WHITE, "cond_black")
    _center(d, 910, "Tandem", 96, CYAN, "cond_black")
    accent_rule(d, RW // 2 - 90, 1040, 180, GOLD)
    _center(d, 1090, "How we started Sofia, Johnny & the family —", 26, SUB)
    _center(d, 1128, "and why your next hire is already online.", 26, SUB)
    d.rounded_rectangle([RW // 2 - 210, 1360, RW // 2 + 210, 1420],
                        radius=30, fill=GOLD)
    _center(d, 1378, "DM SOFIA  for  a  live  demo", 24, (26, 18, 0), "bold")
    _center(d, 1560, "RM QUE  ·  AI AUTOBOTS  ·  BUILT IN THE PH", 18, MUTED, "medium")
    return im


def _story_page(tag, total, pageno, title, title_color, body, blocks, footer_tag="FREE GUIDE"):
    im = new_page()
    d = ImageDraw.Draw(im)
    header(im, tag)
    y = 210
    y = heading(d, MX, y, title, size=44, color=title_color)
    accent_rule(d, MX, y, 120, CYAN_RAW)
    y += 10
    y = para(d, MX, y, body, size=25, color=SUB, lead=40)
    for blk in blocks:
        y = blk(d, y, im)
    footer(im, pageno, total)
    return im


# ── PAGE 2 · the problem ─────────────────────────────────────────────────────
def p_problem(total):
    def b1(d, y, im):
        return callout(d, MX, y, CW, 168, "The miss is silent.",
                       "No one tells you the customer who called, didn't get "
                       "picked up, and quietly went to the shop next door. "
                       "That lead is gone — and you never see it.",
                       GOLD, title_color=WHITE)
    def b2(d, y, im):
        yy = y
        yy = bullet(d, MX, yy, "2am and the shop is dark",
                    "The phone rings. No one picks up.", PINK)
        yy = bullet(d, MX, yy, "A lead lands mid-shift",
                    "You're with a customer, so the message goes cold.", PINK)
        yy = bullet(d, MX, yy, "Follow-up never happens",
                    "The person who said 'maybe' gets no second touch.", PINK)
        return yy
    return _story_page("THE PROBLEM", total, 2,
                       "The small-business gap", WHITE,
                       "Every small-business owner wears too many hats at once. "
                       "The person running the shop can't be everywhere — so calls "
                       "go unanswered, leads go unworked, and follow-ups quietly "
                       "never happen. The Front Office Tandem exists to close that "
                       "gap: two AI agents that take the work off your shoulders.",
                       [b1, b2])


# ── PAGE 3 · meet Sofia ──────────────────────────────────────────────────────
def p_sofia_intro(total):
    def b1(d, y, im):
        avatar_tile(im, RW - MX - 300, y - 6, 300, PINK)
        d.text((RW - MX - 300, y + 312), "SOFIA", font=F(28, "bold"), fill=PINK)
        return y + 300
    def b2(d, y, im):
        yy = y
        yy = bullet(d, MX, yy, "Answers every call", "24/7 — even at 2am and brownout.", PINK)
        yy = bullet(d, MX, yy, "Books it on the calendar", "Confirms the slot, sends the owner a notification.", PINK)
        yy = bullet(d, MX, yy, "Warm, Taglish-ready", "Sounds like a real front desk, not a phone tree.", PINK)
        return yy
    def b3(d, y, im):
        return callout(d, MX, y, CW, 150, "She keeps your own number",
                       "Calls forward to Sofia through your existing line (PH "
                       "telco GSM call-forwarding codes — not the US *72# "
                       "menu). SMS and OTPs still land on your SIM.", PINK)
    return _story_page("MEET SOFIA", total, 3,
                       "Sofia — the AI Receptionist", PINK,
                       "Sofia is the door. She is the first voice a customer hears, "
                       "and she never misses it. She understands what people mean "
                       "— not just which menu button they pressed — and routes "
                       "the conversation to the right place.",
                       [b1, b2, b3])


# ── PAGE 4 · what Sofia does ─────────────────────────────────────────────────
def p_sofia_does(total):
    def b1(d, y, im):
        steps = [
            ("Incoming call", "Shop line rings"),
            ("Sofia answers", "Warm, in Taglish or English"),
            ("Confirms details", "Name, time, reason for visit"),
            ("Books on calendar", "Slot locked, owner notified"),
        ]
        return flow(d, MX, y, steps, CW, PINK)
    def b2(d, y, im):
        return callout(d, MX, y, CW, 150, "If she can't reach you",
                       "Fallback chain: your own PC, then cloud (the ₱3,000 tier), "
                       "then voicemail + alert. The call is never dropped.", GREEN)
    def b3(d, y, im):
        return para(d, MX, y, "Sofia is open-source (MIT) and ships with a "
                    "recorded demo call, so you can hear exactly how she "
                    "sounds before you hire her.", size=22, color=MUTED, lead=34)
    return _story_page("SOFIA · CAPABILITIES", total, 4,
                       "What Sofia handles, start to finish", WHITE,
                       "A call is not just answered — it is worked all the way "
                       "to a confirmed appointment. Here is the flow Sofia runs "
                       "on every incoming call.",
                       [b1, b2, b3])


# ── PAGE 5 · meet Johnny ─────────────────────────────────────────────────────
def p_johnny_intro(total):
    def b1(d, y, im):
        avatar_tile(im, RW - MX - 300, y - 6, 300, GOLD)
        d.text((RW - MX - 300, y + 312), "JOHNNY", font=F(28, "bold"), fill=GOLD)
        return y + 300
    def b2(d, y, im):
        yy = y
        yy = bullet(d, MX, yy, "Qualifies the lead", "Who they are, what they want, when.", GOLD)
        yy = bullet(d, MX, yy, "Answers the real questions", "Product, fit, next step — no hand-off gap.", GOLD)
        yy = bullet(d, MX, yy, "Follows up to a yes", "A cadence, not a one-and-done.", GOLD)
        return yy
    def b3(d, y, im):
        return callout(d, MX, y, CW, 150, "He is the closer",
                       "Where Sofia keeps the customer, Johnny gets the lead. "
                       "When Sofia (or any channel) flags a buyer, Johnny takes "
                       "it from 'interested' to 'decided.'", GOLD)
    return _story_page("MEET JOHNNY", total, 5,
                       "Johnny — the AI Sales Agent", GOLD,
                       "Johnny is the closer. He works the lead the way a good "
                       "salesperson would: he qualifies it, answers the real "
                       "questions, and follows up until it is either a yes or a "
                       "clean no.",
                       [b1, b2, b3])


# ── PAGE 6 · from lead to Deal Room ─────────────────────────────────────────
def p_johnny_does(total):
    def b1(d, y, im):
        steps = [
            ("Lead handoff", "Buyer-intent from Sofia or any channel"),
            ("Qualify", "Budget, timeline, what they need"),
            ("Answer & guide", "Quotes, fit, next step"),
            ("Deal Room", "The lead is worked, tracked, ready"),
        ]
        return flow(d, MX, y, steps, CW, GOLD)
    def b2(d, y, im):
        return callout(d, MX, y, CW, 150, "Tiers, honestly",
                       "Starter / Growth / Custom — no invented bundle discount "
                       "printed. The tandem total is quoted live in chat with "
                       "Johnny.", GOLD)
    def b3(d, y, im):
        return para(d, MX, y, "Johnny is the platform's own AI salesman — "
                    "the t.me/johnny_outbot page is public and already live. "
                    "The proof is the conversation itself.", size=22, color=MUTED, lead=34)
    return _story_page("JOHNNY · CAPABILITIES", total, 6,
                       "From lead to Deal Room", WHITE,
                       "A lead is only worth what happens after it arrives. "
                       "Johnny runs the follow-through: qualification, answers, "
                       "and a follow-up cadence that lands the lead in a Deal "
                       "Room ready for you.",
                       [b1, b2, b3])


# ── PAGE 7 · the tandem ──────────────────────────────────────────────────────
def p_tandem(total):
    def b1(d, y, im):
        avatar_tile(im, MX, y, 150, PINK)
        avatar_tile(im, RW - MX - 150, y, 150, GOLD)
        draw_arrow(d, MX + 150 + 20, y + 75, RW - MX - 150 - 20 - (MX + 150 + 20), CYAN)
        for lx, lab, col in ((MX, "SOFIA", PINK), (RW - MX - 150, "JOHNNY", GOLD)):
            f = F(24, "bold")
            d.text((lx + (150 - d.textlength(lab, font=f)) / 2, y + 168),
                   lab, font=f, fill=col)
        y2 = y + 230
        hflow(d, y2, ["Buyer-intent handoff", "Johnny works the lead", "Deal Room"],
              980, CYAN)
        return y2 + 90
    def b2(d, y, im):
        return callout(d, MX, y, CW, 190, "One front office, two agents",
                       "Sofia and Johnny are sold as ONE product: the Front "
                       "Office Tandem. She is the receptionist who never "
                       "misses a call; he is the sales agent who never lets a "
                       "lead go cold. Together they are the front office a "
                       "small business cannot afford to have on its own.", CYAN)
    def b3(d, y, im):
        _center(d, y, "Sofia keeps the customer. Johnny gets the lead.", 30, WHITE, "bold")
        return y + 60
    return _story_page("THE TANDEM", total, 7,
                       "One front office, two agents", WHITE,
                       "You could hire just one. But the power is in the "
                       "handoff: the moment Sofia senses intent, Johnny is "
                       "already on the lead. No gap, no 'I'll call you back ' "
                       "that never comes.",
                       [b1, b2, b3])


# ── PAGE 8 · how to hire ────────────────────────────────────────────────────
def p_hire(total):
    def b1(d, y, im):
        # Sofia tier cards
        yy = y
        card_w = (CW - 24) // 2
        d.rounded_rectangle([MX, yy, MX + card_w, yy + 150], radius=18,
                            fill=PANEL, outline=LINE, width=2)
        d.text((MX + 26, yy + 22), "Sofia · Basic", font=F(24, "bold"), fill=WHITE)
        d.text((MX + 26, yy + 60), "₱2,500 / mo", font=F(28, "bold"), fill=GOLD)
        d.text((MX + 26, yy + 100), "Runs on your own PC", font=F(19), fill=MUTED)
        x2 = MX + card_w + 24
        d.rounded_rectangle([x2, yy, x2 + card_w, yy + 150], radius=18,
                            fill=PANEL, outline=CYAN_RAW, width=3)
        d.text((x2 + 26, yy + 22), "Sofia · Cloud", font=F(24, "bold"), fill=CYAN)
        d.text((x2 + 26, yy + 60), "₱3,000 / mo", font=F(28, "bold"), fill=GOLD)
        d.text((x2 + 26, yy + 100), "Cloud-included · recommended", font=F(19), fill=MUTED)
        return yy + 150
    def b2(d, y, im):
        yy = y
        yy = bullet(d, MX, yy, "Keep your own number",
                    "PH telco GSM codes, not the US menu. Shop SIM needs a little load.", CYAN)
        yy = bullet(d, MX, yy, "Tandem total",
                    "Quoted live in chat with Johnny — never an invented bundle.", CYAN)
        yy = bullet(d, MX, yy, "Where to start",
                    "DM SOFIA for a live demo · chat @johnny_outbot", GOLD)
        return yy
    return _story_page("HOW TO HIRE", total, 8,
                       "How you hire them", WHITE,
                       "No hiring, no payroll, no headcount. Sofia's price is "
                       "fixed and printed; the tandem total is quoted to you "
                       "directly. Here is the shape of it.",
                       [b1, b2])


# ── PAGE 9 · close ───────────────────────────────────────────────────────────
def p_close(total):
    im = new_page()
    d = ImageDraw.Draw(im)
    header(im, "START HERE")
    y = 240
    _center(d, y, "Your next hire", 80, WHITE, "cond_black")
    _center(d, y + 96, "is already online.", 80, CYAN, "cond_black")
    y += 210
    for ln in ("No headcount.", "No missed calls.", "No un-followed-up leads."):
        _center(d, y, ln, 30, SUB, "bold")
        y += 54
    d.rounded_rectangle([RW // 2 - 230, y + 40, RW // 2 + 230, y + 108],
                        radius=34, fill=GOLD)
    _center(d, y + 60, "DM SOFIA  ·  Chat @johnny_outbot", 24, (26, 18, 0), "bold")
    _center(d, y + 150, "Open-source MIT  ·  recorded demo call", 20, MUTED)
    _center(d, 1560, "RM QUE  ·  AI AUTOBOTS  ·  BUILT IN THE PH", 18, MUTED, "medium")
    footer(im, total, total)
    return im


# ── PAGE 10 · about / honest note ────────────────────────────────────────────
def p_about(total):
    def b1(d, y, im):
        return callout(d, MX, y, CW, 150, "What's live today",
                       "Sofia answers on Messenger (m.me/RMQueOurBusiness). "
                       "Johnny is on Telegram (@johnny_outbot). More doors "
                       "(including WhatsApp) are coming.", GREEN)
    def b2(d, y, im):
        return para(d, MX, y, "This guide is written the way the product "
                    "works — no fake testimonials, no invented pricing, and "
                    "no channel that isn't actually live yet. Where something "
                    "is still in progress, it is named as coming-soon.",
                    size=22, color=MUTED, lead=34)
    def b3(d, y, im):
        yy = y
        yy = bullet(d, MX, yy, "Built in the PH", "For Philippine small business, in PH tone.", VIOLET)
        yy = bullet(d, MX, yy, "Open-source core", "MIT-licensed; the demo call is real.", VIOLET)
        return yy
    return _story_page("ABOUT THIS GUIDE", total, 10,
                       "Honest, like the product", WHITE,
                       "RM Que AI AutoBots builds the small-business AI "
                       "operations layer: the agents that answer, follow up, "
                       "and close. This guide is the free entry point into "
                       "the story.",
                       [b1, b2, b3])


def main():
    renderers = [p_cover, p_problem, p_sofia_intro, p_sofia_does,
                 p_johnny_intro, p_johnny_does, p_tandem, p_hire,
                 p_close, p_about]
    total = len(renderers)
    os.makedirs(ASSET_DIR, exist_ok=True)
    jpeg_dir = os.path.join(HERE, "_pages")
    os.makedirs(jpeg_dir, exist_ok=True)
    paths = []
    for i, fn in enumerate(renderers, 1):
        im = fn(total)
        p = os.path.join(jpeg_dir, f"p{i:02d}.jpg")
        im.convert("RGB").save(p, "JPEG", quality=86)
        paths.append(p)
    out = write_jpeg_pdf(paths, OUT_PDF)
    # keep public/ assets in sync on every build
    import shutil
    shutil.copy(os.path.join(jpeg_dir, "p01.jpg"),
                os.path.join(ASSET_DIR, "ebook-cover.jpg"))
    for src in (AVATAR, LOGO):
        shutil.copy(src, os.path.join(ASSET_DIR, os.path.basename(src)))
    print(f"✅ {out}  ({total} pages)")
    try:
        from pypdf import PdfReader
        r = PdfReader(out)
        print(f"   pypdf OK: {len(r.pages)} pages, "
              f"{r.pages[0].mediabox.width}x{r.pages[0].mediabox.height}")
    except Exception as e:
        print("   pypdf validate skipped:", e)


if __name__ == "__main__":
    main()
