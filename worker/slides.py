# Video worker of Private AI
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE of the worker.

"""Scenes as HTML pages. Everything on them is drawn by this file; texts from outside are only ever shown as text."""

import base64
import html
import math
import unicodedata

WIDTH = 1920
HEIGHT = 1080
AREA_WIDTH = 1680
AREA_HEIGHT = 720
AREA_LEFT = 120
AREA_TOP = 280

COMMA = {'bg', 'cs', 'da', 'de', 'el', 'es', 'et', 'fi', 'fr', 'hr', 'hu', 'id', 'it', 'lt', 'lv', 'nl', 'no', 'pl', 'pt', 'ro',
         'ru', 'sk', 'sl', 'sr', 'sv', 'tr', 'uk', 'vi'}

STYLE = '''
* { box-sizing: border-box; margin: 0; padding: 0; }
body { width: 1920px; background: #f6f7f4; color: #1d2b33;
    font-family: "Noto Sans", "Noto Sans Arabic", "Noto Sans Hebrew", "Noto Sans CJK SC", "DejaVu Sans", sans-serif; }
.frame { position: relative; width: 1920px; height: 1080px; overflow: hidden; padding: 90px 120px 0; }
.frame::before { content: ""; position: absolute; inset: 0 0 auto 0; height: 18px; background: #11697a; }
h1 { height: 170px; display: flex; align-items: center; line-height: 1.2; font-weight: 700; color: #0d4c59; }
.area { position: relative; width: 1680px; height: 720px; margin-top: 20px; }
.label { position: absolute; right: 120px; bottom: 22px; font-size: 28px; color: #4a5b64; }
.off { visibility: hidden; }
.center { display: flex; flex-direction: column; justify-content: center; }
ul { list-style: none; }
li { display: flex; gap: 32px; line-height: 1.35; }
li::before { content: ""; flex: none; width: 18px; height: 18px; margin-top: .45em; border-radius: 50%; background: #d9822b; }
.card { background: #ffffff; border: 3px solid #11697a; border-radius: 20px; padding: 24px; overflow: hidden; line-height: 1.3; }
.card b { display: block; color: #0d4c59; }
.row { display: flex; align-items: stretch; justify-content: center; }
.row + .row { margin-top: 48px; }
.row .card { flex: 1 1 0; max-width: 620px; text-align: center; }
.arrow { flex: none; width: 76px; display: flex; align-items: center; justify-content: center; }
[dir=rtl] .arrow svg { transform: scaleX(-1); }
.times { display: flex; position: relative; }
.times::before { content: ""; position: absolute; left: 0; right: 0; top: 130px; height: 8px; background: #11697a; }
.times > div { flex: 1 1 0; text-align: center; padding: 0 12px; line-height: 1.3; }
.times b { display: flex; height: 110px; align-items: flex-end; justify-content: center; color: #0d4c59; }
.times i { display: block; position: relative; width: 40px; height: 40px; margin: 4px auto 28px; border-radius: 50%;
    background: #d9822b; border: 6px solid #f6f7f4; }
.bar { display: flex; align-items: center; gap: 28px; }
.bar span { flex: none; width: 460px; text-align: end; line-height: 1.15; }
.bar i { display: block; height: 60%; background: #11697a; border-radius: 6px; }
.bar b { color: #0d4c59; white-space: nowrap; }
.unit { text-align: center; color: #4a5b64; }
.line { text-align: center; line-height: 1.3; }
.line b { display: block; font-family: "Noto Serif", "Noto Sans Math", "DejaVu Serif", serif; font-weight: 600; color: #0d4c59; }
.node { position: absolute; display: flex; align-items: center; justify-content: center; text-align: center; font-weight: 700; }
img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; }
svg text { font-size: 32px; fill: #1d2b33; }
'''


def esc(text):
    """Text for HTML."""
    return html.escape(str(text), quote=True)


def em(text):
    """Rough width of a text in units of its font size."""
    return sum(1.05 if unicodedata.east_asian_width(c) in 'WF' else 0.56 for c in str(text))


def size_for(texts, width, height, sizes, gap=0.0):
    """Largest font size at which texts fit below each other. The gap between them is given in units of the font size."""
    for size in sizes:
        lines = sum(max(1, math.ceil(em(text) * size * 1.08 / width)) for text in texts)
        words = max((em(word) for text in texts for word in str(text).split()), default=0)
        cjk = any(unicodedata.east_asian_width(c) in 'WF' for text in texts for c in str(text))
        if lines * size * 1.35 + (len(texts) - 1) * gap * size <= height and (cjk or words * size <= width):
            return size
    return sizes[-1]


def number(value, language):
    """A number for people."""
    value = float(value)
    if abs(value) >= 1000 or value == int(value):
        text = f'{value:,.1f}'.removesuffix('.0').replace(',', '\u202f')
    else:
        text = f'{value:.4g}'
        if 'e' in text:
            text = f'{value:.10f}'.rstrip('0').rstrip('.')
    return text.replace('.', ',') if language in COMMA else text


def shown(index, step):
    """Class of an element that appears in a step, counted from 0."""
    return '' if index < step else ' off'


def points(scene):
    texts = scene['points']
    size = size_for(texts, AREA_WIDTH - 60, AREA_HEIGHT, [54, 48, 42, 36, 32, 28, 24], 0.7) if texts else 48

    def draw(step):
        items = ''.join(f'<li class="{shown(i, step)}" style="margin-bottom:{0.7 * size:.0f}px"><span dir="auto">{esc(text)}'
                        '</span></li>' for i, text in enumerate(texts))
        return f'<ul style="font-size:{size}px;padding-top:30px">{items}</ul>'
    return len(texts), draw


ARROW = ('<svg width="60" height="40" viewBox="0 0 60 40"><path d="M2 20H46M32 5L52 20L32 35" fill="none" stroke="#d9822b" '
         'stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/></svg>')


def card(item, size, cls):
    text = f'<div style="font-size:{size * 0.8:.0f}px;margin-top:10px" dir="auto">{esc(item["text"])}</div>' if item['text'] else ''
    return f'<div class="card{cls}" style="font-size:{size}px"><b dir="auto">{esc(item["label"])}</b>{text}</div>'


def card_size(items, width, height):
    sizes = [size_for([item['label'], item['text']], width, height, [46, 42, 38, 34, 30, 27, 24, 21]) for item in items]
    return min(sizes)


def flow(drawing, _language):
    items = drawing['items']
    across = len(items) if len(items) <= 4 else math.ceil(len(items) / 2)
    rows = [list(enumerate(items))[i:i + across] for i in range(0, len(items), across)]
    size = card_size(items, min(620, (AREA_WIDTH - 76 * across) / across) - 54, 560 / len(rows))

    def draw(step):
        out = ''
        for r, row in enumerate(rows):
            cells = []
            for i, item in row:
                if i:
                    cells.append(f'<div class="arrow{shown(i, step)}">{ARROW}</div>')
                cells.append(card(item, size, shown(i, step)))
            # Rows of different lengths keep the same width of their cards.
            missing = across - len(row)
            cells += ['<div class="arrow off"></div><div class="card off"></div>'] * missing
            if r == 0 and len(rows) > 1:
                cells.insert(0, '<div class="arrow off"></div>')
            out += f'<div class="row">{"".join(cells)}</div>'
        return f'<div class="area center" style="margin:0">{out}</div>'
    return len(items), draw


def compare(drawing, _language):
    items = drawing['items']
    size = card_size(items, min(620, AREA_WIDTH / len(items) - 40) - 54, 480)

    def draw(step):
        cards = '<div style="width:40px"></div>'.join(card(item, size, shown(i, step)) for i, item in enumerate(items))
        return f'<div class="area center" style="margin:0"><div class="row" style="min-height:340px">{cards}</div></div>'
    return len(items), draw


def timeline(drawing, _language):
    items = drawing['items']
    width = AREA_WIDTH / len(items) - 30
    label = min(size_for([item['label']], width, 104, [44, 38, 34, 30, 26, 22, 19]) for item in items)
    size = min(size_for([item['text']], width, 420, [36, 32, 29, 26, 23, 20]) for item in items)

    def draw(step):
        columns = ''.join(f'<div class="{shown(i, step)}" style="font-size:{size}px"><b style="font-size:{label}px" dir="auto">'
                          f'{esc(item["label"])}</b><i></i><span dir="auto">{esc(item["text"])}</span></div>'
                          for i, item in enumerate(items))
        return f'<div class="times" style="margin-top:90px">{columns}</div>'
    return len(items), draw


def bars(drawing, language):
    items = drawing['items']
    height = min(110, (AREA_HEIGHT - 70) / len(items))
    size = min(size_for([item['label']], 450, height, [40, 36, 32, 28, 24, 20, 17]) for item in items)
    most = max(item['value'] for item in items) or 1

    def draw(step):
        out = ''.join(f'<div class="bar{shown(i, step)}" style="height:{height:.0f}px;font-size:{size}px"><span dir="auto">'
                      f'{esc(item["label"])}</span><i style="width:{max(4, 940 * item["value"] / most):.0f}px"></i>'
                      f'<b>{esc(number(item["value"], language))}</b></div>' for i, item in enumerate(items))
        unit = f'<div class="unit" style="font-size:32px;height:60px" dir="auto">{esc(drawing["ylabel"])}</div>'
        return f'<div class="area center" style="margin:0">{out}{unit}</div>'
    return len(items), draw


def formula(drawing, _language):
    items = drawing['items']
    room = AREA_HEIGHT / len(items)
    size = min(size_for([item['label']], AREA_WIDTH, room * 0.55, [92, 80, 68, 58, 50, 42, 36, 30]) for item in items)
    small = min(size_for([item['text']], AREA_WIDTH, room * 0.35, [38, 34, 30, 26, 22]) for item in items)

    def draw(step):
        lines = ''.join(f'<div class="line{shown(i, step)}" style="margin:{room * 0.04:.0f}px 0;font-size:{small}px">'
                        f'<b style="font-size:{size}px" dir="auto">{esc(item["label"])}</b><span dir="auto">'
                        f'{esc(item["text"])}</span></div>' for i, item in enumerate(items))
        return f'<div class="area center" style="margin:0">{lines}</div>'
    return len(items), draw


def cycle(drawing, _language):
    items = drawing['items']
    count = len(items)
    wide, high = 400, 130
    size = min(size_for([item['label']], wide - 54, high - 40, [38, 34, 30, 27, 24, 21, 18]) for item in items)
    places = []
    for i in range(count):
        angle = 2 * math.pi * i / count - math.pi / 2
        places.append((AREA_WIDTH / 2 + 600 * math.cos(angle), AREA_HEIGHT / 2 + 285 * math.sin(angle)))

    def arrow(i):
        (x1, y1), (x2, y2) = places[i], places[(i + 1) % count]
        dx, dy = x2 - x1, y2 - y1
        # The part of the way that is covered by a box, with some space around it.
        hidden = min((wide / 2 + 16) / abs(dx) if dx else 9, (high / 2 + 16) / abs(dy) if dy else 9)
        ends = (x1 + dx * hidden, y1 + dy * hidden, x2 - dx * hidden, y2 - dy * hidden)
        if hidden >= 0.48:
            return ''
        return ('<path d="M{:.0f} {:.0f}L{:.0f} {:.0f}" stroke="#d9822b" stroke-width="7" marker-end="url(#tip)"/>').format(*ends)

    def draw(step):
        # The last arrow closes the circle when everything is there.
        paths = ''.join(arrow(i) for i in range(count) if i + 1 < step or (i == count - 1 and step >= count))
        nodes = ''.join(f'<div class="card node{shown(i, step)}" style="width:{wide}px;height:{high}px;left:{x - wide / 2:.0f}px;'
                        f'top:{y - high / 2:.0f}px;font-size:{size}px"><span dir="auto">{esc(items[i]["label"])}</span></div>'
                        for i, (x, y) in enumerate(places))
        return (f'<svg width="{AREA_WIDTH}" height="{AREA_HEIGHT}" style="position:absolute;left:0;top:0"><defs><marker id="tip" '
                'viewBox="0 0 10 10" refX="7" refY="5" markerWidth="4" markerHeight="4" orient="auto"><path d="M0 0L10 5L0 10z" '
                f'fill="#d9822b"/></marker></defs>{paths}</svg>{nodes}')
    return count, draw


def ticks(low, high):
    """About five round numbers that cover a range."""
    raw = (high - low) / 5
    unit = 10 ** math.floor(math.log10(raw))
    step = next(unit * f for f in (1, 2, 5, 10) if unit * f >= raw * 0.999)
    first = math.floor(low / step + 1e-9)
    last = math.ceil(high / step - 1e-9)
    return [round(i * step, 12) for i in range(first, last + 1)]


def plot(drawing, language):
    curve = drawing['points']
    xs, ys = [p[0] for p in curve], [p[1] for p in curve]
    low, high = min(ys), max(ys)
    if low == high:
        low, high = low - 1, high + 1
    across, up = ticks(min(xs), max(xs)), ticks(low, high)
    left, right, top, bottom = 200, AREA_WIDTH - 60, 60, AREA_HEIGHT - 120

    def x(value):
        return left + (right - left) * (value - across[0]) / (across[-1] - across[0])

    def y(value):
        return bottom - (bottom - top) * (value - up[0]) / (up[-1] - up[0])

    grid = ''.join(f'<path d="M{x(t):.1f} {top}V{bottom}" stroke="#d5dbd8" stroke-width="2"/><text x="{x(t):.1f}" '
                   f'y="{bottom + 44}" text-anchor="middle">{esc(number(t, language))}</text>' for t in across)
    grid += ''.join(f'<path d="M{left} {y(t):.1f}H{right}" stroke="#d5dbd8" stroke-width="2"/><text x="{left - 16}" '
                    f'y="{y(t) + 11:.1f}" text-anchor="end">{esc(number(t, language))}</text>' for t in up)
    grid += f'<path d="M{left} {top}V{bottom}H{right}" fill="none" stroke="#1d2b33" stroke-width="4"/>'
    grid += (f'<text x="{(left + right) / 2}" y="{bottom + 100}" text-anchor="middle">{esc(drawing["xlabel"])}</text>'
             f'<text x="{left}" y="{top - 24}" text-anchor="start">{esc(drawing["ylabel"])}</text>')
    steps = min(6, len(curve) - 1)

    def draw(step):
        known = curve[:1 + math.ceil((len(curve) - 1) * step / steps)] if step else []
        line = ' '.join(f'{x(a):.1f},{y(b):.1f}' for a, b in known)
        marked = known if len(curve) <= 15 else []
        dots = ''.join(f'<circle cx="{x(a):.1f}" cy="{y(b):.1f}" r="10" fill="#d9822b"/>' for a, b in marked)
        return (f'<svg dir="ltr" width="{AREA_WIDTH}" height="{AREA_HEIGHT}">{grid}<polyline points="{line}" fill="none" '
                f'stroke="#d9822b" stroke-width="8" stroke-linejoin="round" stroke-linecap="round"/>{dots}</svg>')
    return steps, draw


DRAWINGS = {'flow': flow, 'cycle': cycle, 'timeline': timeline, 'compare': compare, 'bars': bars, 'plot': plot, 'formula': formula}


def picture(path, mimetype):
    data = base64.b64encode(path.read_bytes()).decode('ascii')

    def draw(_step):
        return f'<img alt="" src="data:{mimetype};base64,{data}">'
    return 0, draw


def frames(scene, language, direction, image=None):
    """All frames of a scene: the first shows what is there from the beginning, and each further one more element."""
    if image:
        count, draw = picture(*image)
    elif scene['type'] == 'diagram' and scene['drawing']:
        count, draw = DRAWINGS[scene['drawing']['kind']](scene['drawing'], language)
    elif scene['type'] == 'clip':
        # The clip is laid over this frame later, see render.py.
        count, draw = 0, lambda step: ''
    else:
        count, draw = points(scene)
    title = size_for([scene['title']], AREA_WIDTH, 170, [68, 60, 52, 46, 40, 34])
    head = f'<h1 style="font-size:{title}px"><span dir="auto">{esc(scene["title"])}</span></h1>'
    label = f'<div class="label" dir="auto">{esc(scene["label"])}</div>' if scene['label'] else ''
    return [f'<div class="frame" dir="{direction}">{head}<div class="area">{draw(step)}</div>{label}</div>'
            for step in range(count + 1)]


def sheet(parts, language):
    """A page with several frames below each other. It cannot load or run anything."""
    policy = "default-src 'none'; img-src data:; style-src 'unsafe-inline'"
    return (f'<!DOCTYPE html><html lang="{esc(language)}"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" '
            f'content="{policy}"><title>Scenes</title><style>{STYLE}</style></head><body>{"".join(parts)}</body></html>')
