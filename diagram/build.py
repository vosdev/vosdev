#!/usr/bin/env python3
"""Builds the clickable homelab diagram in README.md.

GitHub strips CSS and image maps, so the diagram is a grid of small SVG tiles.
Logo tiles are links, the tiles between them are not. To add or remove a service, edit the lists below
(and put its logo in logos/), then run: python3 diagram/build.py

Logos: name.svg, plus name.dark.svg if the dark theme needs another version.
Logos in the orange layers are name.white.svg, single colour.
"""
import base64
import math
import re
from pathlib import Path

# name, logo, link, size
STACK = [
    ('Grafana', 'grafana', 'https://grafana.com', 68),
    ('authentik', 'authentik', 'https://goauthentik.io', 58),
    ('Home Assistant', 'home-assistant', 'https://www.home-assistant.io', 64),
    ('Prometheus', 'prometheus', 'https://prometheus.io', 58),
    ('Ansible', 'ansible', 'https://www.ansible.com', 58),
    ('GitHub Actions', 'github-actions', 'https://github.com/features/actions', 54),
    ('Loki', 'loki', 'https://grafana.com/oss/loki/', 52),
    ('OpenBao', 'openbao', 'https://openbao.org', 62),
    ('Jellyfin', 'jellyfin', 'https://jellyfin.org', 56),
    ('Alloy', 'alloy', 'https://grafana.com/oss/alloy-opentelemetry-collector/', 62),
    ('AdGuard Home', 'adguard-home', 'https://adguard.com/en/adguard-home/overview.html', 54),
]
KUBERNETES = [
    ('Flux', 'flux-cd', 'https://fluxcd.io', 50),
    ('Kubernetes', 'kubernetes', 'https://kubernetes.io', 76),
    ('Cilium', 'cilium', 'https://cilium.io', 50),
    ('Helm', 'helm', 'https://helm.sh', 54),
    ('Envoy Gateway', 'envoy', 'https://gateway.envoyproxy.io', 52),
]
# name, logo, link, caption, width (widths plus 10px gaps must add up to 812)
MICROCLOUD = [
    ('LXD', 'lxd', 'https://canonical.com/lxd', 'VMs and containers', 199),
    ('MicroOVN', 'microovn', 'https://ubuntu.com/docs/microovn/latest/', 'Software-defined network', 239),
    ('Ceph', 'ceph', 'https://ceph.io/en/', 'Cluster storage', 172),
    ('ZFS', 'openzfs', 'https://openzfs.org', 'Local storage', 172),
]
PER_ROW = 7  # the stack gets another row beyond this many logos per row

W, SPLIT, GAP = 840, 540, 10
# Rows under about 70 units leave a gap below them on phones, where a line of text is
# taller than the tile. BOTTOM can be smaller because the panel ends there anyway.
TOP, ROW, BOTTOM, BAND = 70, 83, 36, 60
ORANGE, TILE = '#E95420', '#8a2d09'
THEMES = {
    'light': dict(ink='#1f2328', panel='#f6f8fa', line='#d1d9e0', kube='#eaf1fd', kubeline='#b5cbf5'),
    'dark': dict(ink='#f0f6fc', panel='#151b23', line='#3d444d', kube='#13233f', kubeline='#2a4a82'),
}
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
ROOT = Path(__file__).resolve().parent.parent
LOGOS, OUT = ROOT / 'diagram/logos', ROOT / 'assets'


def rect(x, y, w, h, fill, stroke='none'):
    return f'<rect x="{x+.5}" y="{y+.5}" width="{w-1}" height="{h-1}" rx="6" fill="{fill}" stroke="{stroke}"/>'


def text(x, y, s, size, fill, weight=600):
    return f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{fill}">{s}</text>'


def logo(name, cx, cy, size, theme):
    f = LOGOS / f'{name}.dark.svg'
    if theme == 'light' or not f.exists():
        f = LOGOS / f'{name}.svg'
    data = base64.b64encode(f.read_bytes()).decode()
    return (f'<image x="{cx-size/2:.1f}" y="{cy-size/2:.1f}" width="{size}" height="{size}" '
            f'href="data:image/svg+xml;base64,{data}"/>')


def white(name, x, y, size):
    svg = (LOGOS / f'{name}.white.svg').read_text()
    view = re.search(r'viewBox="([^"]+)"', svg)[1]
    paths = re.sub(r' fill="[^"]*"', '', ''.join(re.findall(r'<path[^>]*/>', svg)))
    return f'<svg x="{x}" y="{y}" width="{size}" height="{size}" viewBox="{view}" fill="#fff">{paths}</svg>'


def save(slug, box, body, theme=None):
    x, y, w, h = box
    name = f'{slug}-{theme}.svg' if theme else f'{slug}.svg'
    (OUT / name).write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x:.10g} {y:g} {w:.10g} {h:g}" width="{w:.10g}" height="{h:g}" '
        f'preserveAspectRatio="none" font-family="{FONT}">{body}</svg>\n')
    return f'assets/{name}'


def image(slug, box, draw, alt, themed):
    """Saves one tile. The <picture> also stops GitHub from linking it to the image file."""
    # Rounded from the left edge, so rounding never adds up along a row.
    edge = lambda x: math.floor(x / W * 1e5 + 1e-6)
    left, right = edge(box[0]), edge(box[0] + box[2])
    width = (right - left) / 1e3
    # Cut exactly at the rounded edges, so all tiles in a row get the same height.
    box = (left * W / 1e5, box[1], (right - left) * W / 1e5, box[3])
    source = ''
    if themed:
        src, dark = (save(slug, box, draw(t), t) for t in ('light', 'dark'))
        source = f'<source media="(prefers-color-scheme: dark)" srcset="{dark}">'
    else:
        src = save(slug, box, draw(None))
    return f'<picture>{source}<img src="{src}" width="{width}%" align="top" alt="{alt}"></picture>'


def strip(slug, y, h, draw, links=(), themed=True, art=None):
    """One full-width row: linked tiles at (slug, name, url, x, width), plain tiles in between.

    `art` holds one logo per link, drawn only on its own tile to keep the files small.
    """
    out, at = '', 0
    for i, (name_slug, name, url, x, w) in enumerate([*links, (None, None, None, W, 0)]):
        # Always cut between the two panels, so their borders line up from row to row.
        stops = [at, SPLIT + GAP / 2, x] if themed and at < SPLIT + GAP / 2 < x else [at, x]
        for n, (a, b) in enumerate(zip(stops, stops[1:])):
            if b - a > 0.01:
                out += image(f'{slug}-gap-{i + 1}' + 'b' * n, (a, y, b - a, h), draw, '', themed)
        if name:
            top = (lambda t: draw(t) + logo(*art[i], t)) if art else draw
            out += f'<a href="{url}" title="{name}">{image(name_slug, (x, y, w, h), top, name, themed)}</a>'
        at = x + w
    return out


def split(items, rows):
    """Spreads items over rows, longer rows first."""
    out, i = [], 0
    for r in range(rows):
        n = math.ceil((len(items) - i) / (rows - r))
        out.append(items[i:i + n])
        i += n
    return out


def main():
    OUT.mkdir(exist_ok=True)
    for old in OUT.glob('*.svg'):
        old.unlink()
    rows = max(2, math.ceil(len(STACK) / PER_ROW))
    panel = TOP + rows * ROW + BOTTOM

    def background(theme):
        c = THEMES[theme]
        return (rect(0, 0, SPLIT, panel, c['panel'], c['line']) + text(16, 28, 'My stack', 16, c['ink'])
                + rect(SPLIT + GAP, 0, W - SPLIT - GAP, panel, c['kube'], c['kubeline'])
                + text(SPLIT + GAP + 14, 28, 'Kubernetes', 16, c['ink']))

    lines = [strip('panel-top', 0, TOP, background)]
    for r, (stack, kube) in enumerate(zip(split(STACK, rows), split(KUBERNETES, rows))):
        y, links, logos = TOP + r * ROW, [], []
        for x0, w0, items, prefix in ((0, SPLIT, stack, 'stack'), (SPLIT + GAP, W - SPLIT - GAP, kube, 'kubernetes')):
            for i, (name, icon, url, size) in enumerate(items):
                cx = x0 + 8 + (w0 - 16) * (i + .5) / len(items)
                nudge = 0 if prefix == 'kubernetes' else (7 if (i + r) % 2 == 0 else -7)
                links.append((f'{prefix}-{icon}', name, url, cx - size / 2, size))
                logos.append((icon, cx, y + ROW / 2 + nudge, size))
        lines.append(strip(f'panel-{r + 1}', y, ROW, background, links, art=logos))
    lines.append(strip('panel-bottom', panel - BOTTOM, BOTTOM + GAP, background))

    def ubuntu(_):
        return rect(0, 0, W, BAND, ORANGE) + white('ubuntu', 20, 15, 30) + text(66, 38, 'Ubuntu', 22, '#fff')
    lines.append(strip('ubuntu', 0, BAND + GAP, ubuntu,
                       [('ubuntu', 'Ubuntu', 'https://ubuntu.com', 14, 134)], False))

    def microcloud(_):
        out, x = rect(0, 0, W, 152, ORANGE) + white('microcloud', 17, 15, 38) + text(66, 42, 'MicroCloud', 22, '#fff'), 14
        for name, icon, _url, caption, w in MICROCLOUD:
            out += (rect(x, 74, w, 64, TILE) + white(icon, x + 14, 90, 32)
                    + text(x + 58, 102, name, 18, '#fff') + text(x + 58, 123, caption, 14, '#ffe3d8', 400))
            x += w + 10
        return out
    lines.append(strip('microcloud-top', 0, 70, microcloud,
                       [('microcloud', 'MicroCloud', 'https://canonical.com/microcloud', 14, 180)], False))
    links, x = [], 14
    for name, icon, url, _caption, w in MICROCLOUD:
        links.append((f'microcloud-{icon}', name, url, x, w))
        x += w + 10
    lines.append(strip('microcloud-parts', 70, 82, microcloud, links, False))

    # No whitespace between tiles: GitHub would render it as gaps.
    html = '<p>' + '<br>'.join(lines) + '</p>'
    readme = ROOT / 'README.md'
    new, n = re.subn(r'(<!-- diagram:start.*?-->\n).*?(\n<!-- diagram:end -->)',
                     lambda m: m[1] + html + m[2], readme.read_text(), flags=re.S)
    if n != 1:
        raise SystemExit('README.md needs one diagram:start / diagram:end pair')
    readme.write_text(new)


if __name__ == '__main__':
    main()
