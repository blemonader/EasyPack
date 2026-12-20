"""Vector artwork used by the window and the Windows executable."""
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon, QPixmap, QPainter
from PySide6.QtSvg import QSvgRenderer

LOGO = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
<defs><linearGradient id="v" x1="0" y1="0" x2="1" y2="1">
<stop stop-color="#8761ff"/><stop offset="1" stop-color="#4732cb"/></linearGradient></defs>
<rect x="1" y="1" width="46" height="46" rx="13" fill="url(#v)"/>
<path fill="#fff" d="M9 17 24 9 39 17 24 25Z"/>
<path fill="#fff" d="M9 20 22.6 27.5V40L9 32.5Z"/>
<path fill="#c4baff" d="M25.4 27.5 39 20v5l-13.6 7.5zm0 7.5L39 27.5v5L25.4 40Z"/>
</svg>"""
ART = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 170">
<defs>
<linearGradient id="a" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#9d8bff"/><stop offset="1" stop-color="#6751ee"/></linearGradient>
<linearGradient id="b" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#806af9"/><stop offset="1" stop-color="#5037cb"/></linearGradient>
<linearGradient id="c" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#fff"/><stop offset="1" stop-color="#e5dfff"/></linearGradient>
</defs>
<ellipse cx="147" cy="130" rx="84" ry="19" fill="#e8e5fa"/>
<ellipse cx="147" cy="136" rx="58" ry="15" fill="#ded8fc"/>
<path d="M43 97Q5 123 81 130M219 119Q280 99 253 65" fill="none" stroke="#b3a8ed" stroke-width="1.5" stroke-dasharray="4 5"/>
<path d="M97 72 150 47 203 72 150 101Z" fill="#4633ad"/>
<path d="M97 72 150 47 129 32 76 55Z" fill="#bfafff"/>
<path d="M150 47 203 72 222 55 172 32Z" fill="#a994ff"/>
<g transform="rotate(-10 149 57)">
<rect x="126" y="13" width="53" height="73" rx="6" fill="#c5baff"/>
<rect x="122" y="10" width="53" height="73" rx="6" fill="url(#c)" stroke="#d4cdff"/>
<path d="M140 31 133 38 140 45M158 31 165 38 158 45M152 29 146 47" stroke="#765cea" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" fill="none"/>
<path d="M134 58H163M134 65H151" stroke="#c3b8fb" stroke-width="3" stroke-linecap="round"/>
</g>
<path d="M97 72 150 96V151L97 126Z" fill="url(#a)"/>
<path d="M150 96 203 72V126L150 151Z" fill="url(#b)"/>
<path d="M97 72 150 96 130 116 76 91Z" fill="#ad9bff"/>
<path d="M150 96 203 72 224 91 170 116Z" fill="#8e79ff"/>
<path d="M105 118 123 127M105 123 116 129" stroke="#d7ccff" stroke-linecap="round" stroke-width="2.5"/>
<path d="M54 55q0 10 10 10-10 0-10 10 0-10-10-10 10 0 10-10M239 23q0 11 11 11-11 0-11 11 0-11-11-11 11 0 11-11" fill="#9380fb"/>
<circle cx="75" cy="26" r="3.5" fill="#fcad77"/><circle cx="238" cy="126" r="4" fill="#fcad77"/>
</svg>"""

PATHS = {
    "clock": "M4 12a8 8 0 1 0 2-5M3 3v6h6M12 7v6l3 2",
    "save": "M4 3h13l4 4v14H3V3ZM8 3v6h8V3M8 21v-7h8v7",
    "folder": "M3 18V6Q3 4 5 4H10L13 7H20Q22 7 22 9V18Q22 20 20 20H5Q3 20 3 18ZM3 10H21",
    "gear": "M3 7H6M12 7H21M3 17H12M18 17H21M6 7a3 3 0 1 0 6 0a3 3 0 1 0 -6 0M12 17a3 3 0 1 0 6 0a3 3 0 1 0 -6 0",
    "log": "M4 3H20Q21 3 21 5V19Q21 21 19 21H5Q3 21 3 19V5Q3 3 4 3ZM7 9L10 12 7 15M13 15H17",
    "cube": "M12 2 21 7V17L12 22 3 17V7ZM3 7 12 12 21 7M12 12V22M7.5 4.5 16.5 9.5",
    "zip": "M4 7H20V21H4ZM3 3H21V7H3ZM11 11H13M11 14H13M11 17H13",
    "play": "M7 4 20 12 7 20Z",
    "scan": "M3 8V3H8M16 3H21V8M21 16V21H16M8 21H3V16M5 12H19",
    "arrow": "M5 12H19M13 6L19 12 13 18",
    "file": "M5 3H14L19 8V21H5ZM14 3V8H19M9 13H15M9 17H13",
    "down": "M6 9 12 15 18 9",
}


def render(svg: str, width: int, height: int):
    pix = QPixmap(width * 2, height * 2)
    pix.fill(Qt.transparent)
    paint = QPainter(pix)
    QSvgRenderer(svg.encode()).render(paint)
    paint.end()
    pix.setDevicePixelRatio(2)
    return pix


def icon(key: str, color="#6552da"):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
           f'<path d="{PATHS[key]}" fill="none" stroke="{color}" stroke-width="1.8" '
           'stroke-linejoin="round" stroke-linecap="round"/></svg>')
    return QIcon(render(svg, 20, 20))
