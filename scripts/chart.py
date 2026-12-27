"""Generate a self-contained, accessible contribution calendar. No external fonts or images."""
from datetime import date, timedelta
from html import escape

MONTHS = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()
COLORS = {
    'dark': ('#f0f6fc', '#9eaab6', '#303841', '#0d1117', '#c5d6e0',
             ['#1b232c', '#0e4429', '#006d32', '#26a641', '#39d353']),
    'light': ('#1f2328', '#576270', '#d1d9e0', '#ffffff', '#1f2328',
              ['#eff2f5', '#aceebb', '#4ac26b', '#2da44e', '#116329'])
}


def short_date(iso):
    d = date.fromisoformat(iso)
    return f'{d.day:02} {MONTHS[d.month-1]} {d.year}'


def summary(data):
    n = len(data['days'])
    return (f"Noobosaurus on YesWeHack as of {short_date(data['as_of'])}. "
            f"{data['reports']:,} reports, {data['points']:,} points, rank {data['rank']:,}. "
            f"Public activity on {n} {'day' if n == 1 else 'days'} in {data['as_of'][:4]}.")


def calendar(data, theme, mobile):
    end = date.fromisoformat(data['as_of'])
    year = end.year
    w, h = (402, 422) if mobile else (842, 250)
    fg, dim, rule, bg, edge, levels = COLORS[theme]
    stats = [(f"{data['reports']:,}", 'Reports'), (f"{data['points']:,}", 'Points'),
             (f"#{data['rank']:,}", 'Rank')]
    name = 'Noobosaurus  ·  ' + short_date(data['as_of'])
    count = len(data['days'])
    footer = f"{count} {'day' if count == 1 else 'days'} with public activity in {year}"
    desc = summary(data) + ' Green intensity shows 0, 1, 2, 3 or at least 4 public entries per day.'
    nodes = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        'role="img" aria-labelledby="title description" '
        'font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Liberation Sans, Arial, sans-serif">',
        f'<title id="title">Noobosaurus on YesWeHack</title><desc id="description">{escape(desc)}</desc>',
        f'<rect width="100%" height="100%" fill="{bg}"/>'
    ]

    def text(x, y, value, size, weight=400, color=fg, anchor='start'):
        nodes.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
                     f'fill="{color}" text-anchor="{anchor}">{escape(value)}</text>')

    def line(x, y, x2, y2):
        nodes.append(f'<path d="M{x} {y} L{x2} {y2}" stroke="{rule}"/>')

    def tile(x, y, size, n, stamp=None):
        title = ''
        attr = ''
        if stamp:
            attr = f' data-day="{stamp}"'
            title = f"<title>{short_date(stamp)} · {n} public {'entry' if n == 1 else 'entries'}</title>"
        nodes.append(f'<rect x="{round(x,2)}" y="{round(y,2)}" rx="{2 if mobile else 2.4}" '
                     f'width="{size}" height="{size}" stroke="{edge}" stroke-width=".8" '
                     f'stroke-opacity=".08" fill="{levels[min(n, 4)]}"{attr}>{title}</rect>')

    def grid(first, last, left, top, cell):
        if first > end:
            return
        origin = first - timedelta(days=(first.weekday()+1) % 7)
        cols = (last-origin).days // 7 + 1
        pitch = min(13.65 if mobile else 15.14, (w-left-cell-1)/(cols-1))
        d = first
        size = 11 if mobile else 12
        while d <= min(end, last):
            col, row = divmod((d-origin).days, 7)
            x = left + col*pitch
            if d.day == 1:
                text(round(x, 2), top-9, MONTHS[d.month-1], size, 400, dim)
            stamp = d.isoformat()
            tile(x, top+row*pitch, cell, data['days'].get(stamp, 0), stamp)
            d += timedelta(days=1)
        for row, label in ((1, 'Mon'), (3, 'Wed'), (5, 'Fri')):
            text(1, round(top+row*pitch+cell/2+4, 2), label, size, 400, dim)

    if mobile:
        text(1, 23, 'YesWeHack', 21, 700)
        text(w-1, 23, name, 12, 400, dim, 'end')
        line(1, 38.5, w-1, 38.5)
        for i, (num, label) in enumerate(stats):
            x = 67 + 134*i
            if i:
                line(x-67, 53, x-67, 91)
            text(x, 69, num, 21, 700, fg, 'middle')
            text(x, 89, label, 12, 400, dim, 'middle')
        grid(date(year, 1, 1), date(year, 6, 30), 34, 130, 11.3)
        grid(date(year, 7, 1), date(year, 12, 31), 34, 267, 11.3)
        y = 396 if end.month > 6 else 259
        if end.month <= 6:
            nodes[0] = nodes[0].replace('422', '285')
    else:
        text(1, 26, 'YesWeHack', 22, 700)
        text(1, 48, name, 13, 400, dim)
        for i, (num, label) in enumerate(stats):
            x = 550 + 113*i
            if i:
                line(x-56.5, 8, x-56.5, 47)
            text(x, 26, num, 22, 700, fg, 'middle')
            text(x, 48, label, 13, 400, dim, 'middle')
        line(1, 65.5, w-1, 65.5)
        grid(date(year, 1, 1), date(year, 12, 31), 40, 101, 12.25)
        y = 234
    text(1, y, footer, 13 if mobile else 14, 600)
    cell, step, size = (10, 13, 11) if mobile else (12, 15, 12)
    start = w - (33 if mobile else 38) - 5*step
    text(start-8, y, 'Less', size, 400, dim, 'end')
    for i in range(5):
        tile(start+i*step, y-cell+1, cell, i)
    text(w-1, y, 'More', size, 400, dim, 'end')
    return '\n'.join(nodes) + '\n</svg>\n'
