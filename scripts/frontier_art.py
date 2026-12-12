"""Original vector artwork for the GateX Technology Frontiers print series."""
import hashlib
import math
from datetime import date
from reportlab.lib.colors import HexColor
from reportlab.pdfbase.pdfmetrics import stringWidth

PAPER = '#F9F6EB'
INK = '#112930'
# Ink, ground, highlight. All shapes are drawn in PDF points, never rasterized.
PALETTES = [
    ('#10284E', '#245BD9', '#B7E3FF'),
    ('#102E29', '#008171', '#BCE69C'),
    ('#401E27', '#D84A28', '#FFCB82'),
    ('#281F50', '#6550C6', '#DED1F8'),
    ('#062F45', '#147D9B', '#A0F4E0'),
    ('#351622', '#B63359', '#FFB8A6'),
    ('#181E2C', '#C38A26', '#FFE7A6'),
]


def theme(edition):
    day = date.fromisoformat(edition['publishedAt'][:10])
    n = (date(2026, 12, 11) - day).days
    return PALETTES[n % len(PALETTES)], n % 6


def mix(a, b, ratio):
    lhs, rhs = HexColor(a), HexColor(b)
    return lhs.clone(red=lhs.red+(rhs.red-lhs.red)*ratio,
                     green=lhs.green+(rhs.green-lhs.green)*ratio,
                     blue=lhs.blue+(rhs.blue-lhs.blue)*ratio)


def polygon(c, points, colour):
    line = c.beginPath()
    line.moveTo(*points[0])
    for point in points[1:]:
        line.lineTo(*point)
    line.close()
    c.setFillColor(colour)
    c.drawPath(line, stroke=0, fill=1)


def strata(c, dark, mid, light, phase):
    """Diminishing, engraved elliptical plates."""
    c.translate(315, 211)
    c.rotate(19 + phase * 4)
    for i in range(11):
        t = i / 10
        r = 368 - 266 * t
        y = -248 + 384 * t
        x = -66 + 118 * t
        shade = mix(dark, mid, .18 + .76 * t)
        c.setFillColor(shade)
        c.ellipse(x-r, y-.315*r, x+r, y+.315*r, fill=1, stroke=0)
        c.setStrokeColor(mix(mid, light, .64 + .36*t))
        for k in range(10 if i < 10 else 26):
            a = r * (1-k*(.018 if i < 10 else .032))
            c.setLineWidth(1.2 if k == 0 else .52)
            c.ellipse(x-a, y-.315*a, x+a, y+.315*a)
        if i == 10:
            c.setFillColor(HexColor(light))
            c.ellipse(x-21, y-6.6, x+21, y+6.6, fill=1, stroke=0)


def folds(c, dark, mid, light, phase):
    """A perspective study of alternating light and shadow."""
    c.translate(-40, -55)
    c.rotate(12)
    for i in range(11):
        x = -42 + 77*i
        top = 170 + 285*math.sin(.55 + .23*i + phase*.3)
        polygon(c, [(x, -160), (x, top-40), (x+52, top), (x+52, -160)], HexColor(light))
        polygon(c, [(x+52,-160), (x+52,top), (x+77,top-55), (x+77,-160)], HexColor(dark))
        for j in range(16):
            a = x+j*3.25
            polygon(c, [(a,-160), (a,top-40+j*2.5), (a+3.4,top-37.4+j*2.5), (a+3.4,-160)],
                    mix(mid, light, (.95-j/17)**1.4))
        c.setLineWidth(.55)
        c.setStrokeColor(HexColor(dark))
        for j in range(3,150):
            yy = top - 4.4*j
            if yy < -120:
                break
            c.line(x, yy-40, x+52, yy)


def orbits(c, dark, mid, light, phase):
    """An off-axis nested set of open rings."""
    c.translate(262, 139)
    c.rotate(-23 + phase*15)
    c.setFillColor(HexColor(dark))
    c.circle(0, 0, 302, fill=1, stroke=0)
    for i in range(45):
        r = 298 - 6.2*i
        c.setLineWidth(4.6)
        c.setStrokeColor(mix(light, mid, i/51))
        c.arc(-r,-r,r,r, 36+i*1.45, 242+.93*i)
    c.setFillColor(HexColor(light))
    c.circle(243, 63, 54, fill=1, stroke=0)


def ribbons(c, dark, mid, light, phase):
    """Two ruled surfaces intersect in a continuous twist."""
    for k in range(2):
        for i in range(134):
            t = i / 133
            u = 1-t
            a = -25 + t * 333
            b = 155 + u * 285
            curve = c.beginPath()
            curve.moveTo(-15, a)
            curve.curveTo(241 + 35*phase, a+400, 255, b-490, 640, b)
            c.setStrokeColor(mix(dark, mid, t) if not k else mix(mid, light, t))
            c.setLineWidth(1.9)
            c.drawPath(curve)
        c.translate(610, 480)
        c.rotate(180)


def aperture(c, dark, mid, light, phase):
    c.translate(310, 173)
    c.rotate(-25 + phase*10)
    for i in range(39):
        side = 540 * (.933 ** i)
        c.rotate(4.1)
        c.setFillColor(HexColor(dark if i%2 else light))
        c.rect(-side*.5, -side*.5, side, side, fill=1, stroke=0)
        c.setFillColor(mix(mid, light, .19))
        c.rect(-side*.5+1.35, -side*.5+1.35, side-2.7, side-2.7, fill=1, stroke=0)
    c.setFillColor(HexColor(dark))
    c.circle(0, 0, 12, fill=1, stroke=0)


def tides(c, dark, mid, light, phase):
    for bank in range(3):
        for i in range(52):
            t = i / 51
            level = 360 - 92*bank - t*105
            wave = c.beginPath()
            wave.moveTo(-12, level-70)
            wave.curveTo(172, level+180-128*bank, 298+phase*100, level-345+t*160, 620, level+50)
            wave.lineTo(620,-24)
            wave.lineTo(-12,-24)
            wave.close()
            c.setFillColor(mix(mid, dark, (t+bank)/3))
            c.setStrokeColor(mix(light, mid, .7*t))
            c.setLineWidth(.88)
            c.drawPath(wave, fill=1, stroke=1)


def artwork(c, edition, width, height):
    palette, motif = theme(edition)
    phase = int(hashlib.sha256(edition['id'].encode()).hexdigest()[:4], 16) / 65535
    c.saveState()
    mask = c.beginPath()
    mask.rect(0, 0, width, height)
    c.clipPath(mask, stroke=0)
    c.scale(width/595, height/465)
    c.setFillColor(HexColor(palette[1]))
    c.rect(-1,-1,597,467,stroke=0,fill=1)
    (strata, folds, orbits, ribbons, aperture, tides)[motif](c, *palette, phase)
    c.restoreState()


def headline(text, width, height):
    """Fit real, measured type. Prefer balanced lines and phrase boundaries."""
    words = text.split()
    # Score possible line breaks in font units, favouring punctuation and
    # preserving short prepositions with the phrase that follows them.
    widths = [stringWidth(word, 'GXDisplay', 1) for word in words]
    space = stringWidth(' ', 'GXDisplay', 1)
    best = None
    for size in range(61, 15, -1):
        if best and size < best[1]-15:
            break
        dp = {0: (0, [])}
        for end in range(1, len(words)+1):
            used = -space
            for start in range(end-1, -1, -1):
                used += widths[start]+space
                if used*size > width:
                    break
                if start not in dp:
                    continue
                cost, lines = dp[start]
                if (len(lines)+1)*size*1.045 > height or len(lines) >= 6:
                    continue
                cost += .75 + (1-used*size/width)**2 * 2.6
                if end != len(words):
                    if words[end-1].lower() in ('the','to','a','an','of','and','or','for','in','at','with','will','its'):
                        cost += .5
                    if words[end-1].endswith((',',':',';')):
                        cost -= .55
                if end not in dp or cost < dp[end][0]:
                    dp[end] = (cost, lines + [' '.join(words[start:end])])
        if len(words) in dp:
            penalty, lines = dp[len(words)]
            score = penalty + .061*(61-size) + .18*max(0, 43-size)
            if best is None or score < best[0]:
                best = (score,size,lines)
    if best:
        return best[1], best[2]
    # A single unbroken technical identifier may need character wrapping.
    lines = ['']
    for ch in text:
        if stringWidth(lines[-1]+ch, 'GXDisplay', 18) > width:
            lines.append('')
        lines[-1] += ch
    if len(lines)*19 > height:
        raise ValueError('Title exceeds the available cover area')
    return 18, lines


def wordmark(c, x, y, size):
    mark = c.beginText(x, y)
    mark.setFont('GXB', size)
    mark.setCharSpace(-.055*size)
    mark.textOut('GateX')
    mark.setCharSpace(0)
    c.drawText(mark)


def front(c, edition, width, height, title, photograph=None):
    edge = 39
    c.setFillColor(HexColor(PAPER))
    c.rect(0,0,width,height,fill=1,stroke=0)
    palette, _ = theme(edition)
    c.setFillColor(HexColor(INK))
    wordmark(c, edge, height-54, 28)
    c.setFont('GX', 11)
    c.drawRightString(width-edge, height-53, edition['sourceDate'])
    c.setStrokeColor(HexColor(INK))
    c.setLineWidth(.9)
    c.line(edge,height-70,width-edge,height-70)
    c.setFillColor(HexColor(palette[0]))
    series = c.beginText(edge+1, height-101)
    series.setFont('GXB', 10.8)
    series.setCharSpace(2)
    series.textOut('TECHNOLOGY FRONTIERS')
    series.setCharSpace(0)
    c.drawText(series)
    size, lines = headline(title, width-2*edge-3, 225)
    c.setFillColor(HexColor(INK))
    c.setFont('GXDisplay', size)
    y = height-123-size*.8
    for line in lines:
        c.drawString(edge-1, y, line)
        y -= size*1.045
    limit = min(height-305, y+size*.78-35)
    if photograph:
        c.saveState()
        aw, ah = photograph.getSize()
        scale = max(width/aw,limit/ah)
        clip = c.beginPath()
        clip.rect(0,0,width,limit)
        c.clipPath(clip,stroke=0)
        c.drawImage(photograph,(width-aw*scale)/2,(limit-ah*scale)/2,width=aw*scale,height=ah*scale)
        c.restoreState()
    else:
        artwork(c, edition, width, limit)
