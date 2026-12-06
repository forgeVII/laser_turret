"""Generate a concise, ECE-focused 5th-Semester Hardcopy Project Report PDF.

College formatting compliance:
- Page size: A4 (210 x 297 mm)
- Margins: 1.0 inch (72 pt) on all four sides
- Body font: Times New Roman, 12 pt, Regular, Justified, 1.5 line spacing (18 pt leading)
- Headings: Times New Roman, Bold (14.5 pt Chapter, 12.5 pt Section)
- Monospace inline/blocks: Consolas
- Clean footer page numbers only (no running top header, no List of Figures/Tables page)
- Continuous chapter flow (no forced page breaks leaving empty half-pages)
- Cover page & name slip intentionally omitted (user will attach separately)
- Reserved placeholder included for the user's schematic diagram
"""

import os
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT, TA_JUSTIFY
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.platypus import (
    BaseDocTemplate,
    PageTemplate,
    Frame,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    Image,
    PageBreak,
    HRFlowable,
    KeepTogether,
    Flowable,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(BASE_DIR)
OUT_PDF = os.path.join(BASE_DIR, "Multi_Input_Laser_Turret_Report.pdf")

# ---------------------------------------------------------------------------
# Font Registration (TrueType Windows system fonts)
# ---------------------------------------------------------------------------
FONT_DIR = r"C:\Windows\Fonts"
pdfmetrics.registerFont(TTFont("TNR", os.path.join(FONT_DIR, "times.ttf")))
pdfmetrics.registerFont(TTFont("TNR-Bold", os.path.join(FONT_DIR, "timesbd.ttf")))
pdfmetrics.registerFont(TTFont("TNR-Italic", os.path.join(FONT_DIR, "timesi.ttf")))
pdfmetrics.registerFont(TTFont("TNR-BoldItalic", os.path.join(FONT_DIR, "timesbi.ttf")))
registerFontFamily(
    "TNR",
    normal="TNR",
    bold="TNR-Bold",
    italic="TNR-Italic",
    boldItalic="TNR-BoldItalic",
)

pdfmetrics.registerFont(TTFont("Consolas", os.path.join(FONT_DIR, "consola.ttf")))
pdfmetrics.registerFont(TTFont("Consolas-Bold", os.path.join(FONT_DIR, "consolab.ttf")))
registerFontFamily("Consolas", normal="Consolas", bold="Consolas-Bold")

# ---------------------------------------------------------------------------
# Typography Styles (12 pt Times New Roman, 1.5 line spacing = 18 pt leading)
# ---------------------------------------------------------------------------
BODY = ParagraphStyle(
    "Body",
    fontName="TNR",
    fontSize=12,
    leading=18,
    alignment=TA_JUSTIFY,
    textColor=colors.black,
    spaceAfter=4,
)

BULLET = ParagraphStyle(
    "Bullet",
    parent=BODY,
    leftIndent=18,
    firstLineIndent=-11,
    spaceAfter=2.5,
)

BULLET_LEFT = ParagraphStyle(
    "BulletLeft",
    parent=BULLET,
    alignment=TA_LEFT,
)

CHAPTER_TITLE = ParagraphStyle(
    "ChapterTitle",
    fontName="TNR-Bold",
    fontSize=14.5,
    leading=19,
    alignment=TA_LEFT,
    textColor=colors.black,
    spaceBefore=9,
    spaceAfter=3,
    keepWithNext=True,
)

FRONT_TITLE = ParagraphStyle(
    "FrontTitle",
    fontName="TNR-Bold",
    fontSize=14.5,
    leading=19.5,
    alignment=TA_CENTER,
    textColor=colors.black,
    spaceBefore=2,
    spaceAfter=6,
    keepWithNext=True,
)

H2 = ParagraphStyle(
    "Heading2",
    fontName="TNR-Bold",
    fontSize=12.5,
    leading=17.5,
    alignment=TA_LEFT,
    textColor=colors.black,
    spaceBefore=6,
    spaceAfter=3,
    keepWithNext=True,
)

CAPTION = ParagraphStyle(
    "Caption",
    fontName="TNR-Bold",
    fontSize=10.5,
    leading=14,
    alignment=TA_CENTER,
    textColor=colors.black,
    spaceBefore=3,
    spaceAfter=7,
)

TABLE_CAPTION = ParagraphStyle(
    "TableCaption",
    fontName="TNR-Bold",
    fontSize=10.5,
    leading=14,
    alignment=TA_CENTER,
    textColor=colors.black,
    spaceBefore=6,
    spaceAfter=3,
    keepWithNext=True,
)

TH = ParagraphStyle(
    "TableHeader",
    fontName="TNR-Bold",
    fontSize=10,
    leading=13,
    alignment=TA_LEFT,
    textColor=colors.black,
)

TD = ParagraphStyle(
    "TableCell",
    fontName="TNR",
    fontSize=9.3,
    leading=11.6,
    alignment=TA_LEFT,
    textColor=colors.black,
)

TD_CENTER = ParagraphStyle(
    "TableCellCenter",
    parent=TD,
    alignment=TA_CENTER,
)

TOC_CH = ParagraphStyle(
    "TOCChapter",
    fontName="TNR-Bold",
    fontSize=9.4,
    leading=11.0,
    textColor=colors.black,
)

TOC_SEC = ParagraphStyle(
    "TOCSection",
    fontName="TNR",
    fontSize=8.9,
    leading=10.5,
    leftIndent=14,
    textColor=colors.black,
)

TOC_NUM = ParagraphStyle(
    "TOCNum",
    fontName="TNR",
    fontSize=9.0,
    leading=10.5,
    alignment=TA_RIGHT,
    textColor=colors.black,
)

CONTENT_W = A4[0] - 2 * inch  # 451.275 pt


# ---------------------------------------------------------------------------
# Custom Flowables
# ---------------------------------------------------------------------------
class SectionMarker(Flowable):
    """Zero-height marker to record exact page numbers for TOC."""

    def __init__(self, kind, title, level=1):
        super().__init__()
        self.kind = kind
        self.title = title
        self.level = level
        self.width = 0
        self.height = 0

    def draw(self):
        pass


class SchematicPlaceholder(Flowable):
    """Compact reserved technical frame for inserting the schematic diagram later."""

    def __init__(self, width, height):
        super().__init__()
        self.width = width
        self.height = height

    def draw(self):
        c = self.canv
        w, h = self.width, self.height
        c.saveState()

        c.setFillColor(colors.HexColor("#FAFAFA"))
        c.setStrokeColor(colors.HexColor("#222222"))
        c.setLineWidth(1.1)
        c.rect(0, 0, w, h, stroke=1, fill=1)

        c.setDash(6, 4)
        c.setLineWidth(0.8)
        c.setStrokeColor(colors.HexColor("#555555"))
        c.rect(7, 7, w - 14, h - 14, stroke=1, fill=0)
        c.setDash()

        c.setFillColor(colors.black)
        c.setFont("TNR-Bold", 12)
        c.drawCentredString(w / 2, h - 28, "[ RESERVED SPACE FOR SYSTEM SCHEMATIC DIAGRAM ]")

        c.setFont("TNR-Italic", 10)
        c.setFillColor(colors.HexColor("#333333"))
        c.drawCentredString(
            w / 2,
            h - 44,
            "Attach printed circuit/interface sheet here before binding (or embed image in report/generate_report.py).",
        )

        box_w = w - 44
        box_h = h - 66
        bx = 22
        by = 14
        c.setFillColor(colors.white)
        c.setStrokeColor(colors.HexColor("#999999"))
        c.setLineWidth(0.6)
        c.rect(bx, by, box_w, box_h, stroke=1, fill=1)

        item_style = ParagraphStyle(
            "PlaceholderItem",
            fontName="TNR",
            fontSize=9.2,
            leading=11.5,
            alignment=TA_LEFT,
            textColor=colors.black,
        )
        items = [
            "<b>Checklist for Schematic Sheet:</b>",
            "1. <b>External 5 V Dual-Rail Supply:</b> Label as <i>'External supply used for testing &mdash; not designed by group'</i> (Rail 1: 5 V logic &rarr; ESP32 VIN &amp; Blue Pill 5V; Rail 2: 5 V/2 A &rarr; Servos &amp; Laser; single Common GND).",
            "2. <b>ESP32 &harr; STM32 UART Crossing:</b> ESP32 GPIO1 (TX) &rarr; Header 3 &rarr; STM32 PA10 (RX); GPIO3 (RX) &larr; Header 4 &larr; PA9 (TX) at 115200 baud.",
            "3. <b>STM32 Pins &amp; Laser Switch:</b> PA1 &rarr; Pan Servo; PA0 &rarr; Tilt Servo; PA2 &rarr; 1 k&Omega; &rarr; BC547 Base (Emitter to GND, Collector to Laser &minus;, Laser + to 5 V actuator rail); PA13/PA14 SWD.",
            "4. <b>Protocol Summary:</b> <font name='Consolas' size='8.5'>S&lt;pan&gt;,&lt;tilt&gt;</font> = move + laser ON | <font name='Consolas' size='8.5'>F</font> = laser OFF &amp; hold | 2 s watchdog = laser OFF.",
        ]
        inner_w = box_w - 20
        cur_y = by + box_h - 10
        for item_html in items:
            para = Paragraph(item_html, item_style)
            _, ph = para.wrapOn(c, inner_w, 80)
            cur_y -= ph
            para.drawOn(c, bx + 10, cur_y)
            cur_y -= 3

        c.restoreState()


def to_roman(num):
    val = [1000, 900, 500, 400, 100, 90, 50, 40, 10, 9, 5, 4, 1]
    syb = ["m", "cm", "d", "cd", "c", "xc", "l", "xl", "x", "ix", "v", "iv", "i"]
    roman_num = ""
    i = 0
    while num > 0:
        for _ in range(num // val[i]):
            roman_num += syb[i]
            num -= val[i]
        i += 1
    return roman_num


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def p(text, style=BODY):
    return Paragraph(text, style)


def b(text, style=BULLET):
    return Paragraph(f"&bull;&nbsp;&nbsp;{text}", style)


class ChapterHeaderFlowable(Flowable):
    """Atomic Chapter Title + horizontal rule with keepWithNext=True."""

    def __init__(self, title, width, style, space_before=10):
        super().__init__()
        self.para = Paragraph(title, style)
        self.width = width
        self.keepWithNext = True
        self.space_before = space_before
        self._pw = width
        self._ph = 0

    def getSpaceBefore(self):
        return self.space_before

    def wrap(self, availWidth, availHeight):
        self._pw, self._ph = self.para.wrapOn(self.canv, availWidth, availHeight)
        self.height = self._ph + 8
        return availWidth, self.height

    def draw(self):
        self.para.drawOn(self.canv, 0, 8)
        self.canv.saveState()
        self.canv.setStrokeColor(colors.black)
        self.canv.setLineWidth(1.0)
        self.canv.line(0, 4, self.width, 4)
        self.canv.restoreState()


def ch(title, first_h2=None, first=False):
    st = ParagraphStyle("ChFirst", parent=CHAPTER_TITLE, spaceBefore=0, spaceAfter=0)
    hdr = ChapterHeaderFlowable(title, CONTENT_W, st, space_before=0 if first else 10)
    hdr._toc_info = (1, title)
    items = [hdr]
    if first_h2:
        sub = Paragraph(first_h2, H2)
        sub._toc_info = (2, first_h2)
        items.append(sub)
    return items


def h2(title):
    sub = Paragraph(title, H2)
    sub._toc_info = (2, title)
    return [sub]


def make_table(caption_text, headers, rows, col_widths, center_cols=None):
    center_cols = set(center_cols or [])
    data = [[Paragraph(h, TH) for h in headers]]
    for row in rows:
        data.append([
            Paragraph(str(cell), TD_CENTER if idx in center_cols else TD)
            for idx, cell in enumerate(row)
        ])
    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EAEAEA")),
        ("GRID", (0, 0), (-1, -1), 0.6, colors.HexColor("#333333")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 1.8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1.8),
    ]))
    return [
        Paragraph(caption_text, TABLE_CAPTION),
        tbl,
        Spacer(1, 2),
    ]


def make_figure(img_path, caption_text, max_w=CONTENT_W, max_h=190):
    from PIL import Image as PILImage
    with PILImage.open(img_path) as im:
        iw, ih = im.size
    scale = min(max_w / iw, max_h / ih)
    draw_w, draw_h = iw * scale, ih * scale
    img = Image(img_path, width=draw_w, height=draw_h)
    img.hAlign = "CENTER"
    return KeepTogether([
        Spacer(1, 4),
        img,
        Paragraph(caption_text, CAPTION),
    ])


# ---------------------------------------------------------------------------
# Report Content Builder
# ---------------------------------------------------------------------------
def build_story(toc_rows=None):
    toc_rows = toc_rows or []
    story = []

    # ==================== FRONT MATTER (Page i): ABSTRACT + TOC ====================
    story.append(SectionMarker("toc", "ABSTRACT", level=1))
    story.append(Paragraph("ABSTRACT", FRONT_TITLE))
    story.append(HRFlowable(width="100%", thickness=1.0, color=colors.black, spaceBefore=0, spaceAfter=6))

    story.append(p(
        "The <b>Multi-Input Laser Turret</b> is a wireless pan-and-tilt optical aiming system built on a "
        "decoupled three-tier architecture: a <b>PC Host</b> (vision, mode selection, ballistic simulation, and "
        "aiming geometry), an <b>ESP32 module</b> operating as a transparent SoftAP-to-UART wireless bridge "
        "(<i>TURRET_LINK</i> at <font name='Consolas' size='10.5'>192.168.4.1:8888</font>), and an "
        "<b>STM32F103C8T6 (Blue Pill)</b> microcontroller driving two SG90 servos "
        "(<font name='Consolas' size='10.5'>PA1/PA0</font>) and a 5 V TTL laser switched via a BC547 NPN "
        "transistor (<font name='Consolas' size='10.5'>PA2</font>). Beyond the physical rig, an upgraded "
        "<b>Wokwi STM32 Digital Twin</b> paired with a 60 FPS Python 3D Ballistic Dashboard simulates manual "
        "and autonomous target engagement with 3D quadratic air drag and sideways crosswind compensation."
    ))
    story.append(p(
        "Focusing on embedded electronics, mechanical calibration, and fail-safe control, the hardware enforces "
        "hard travel bounds (Pan X: 50&deg;&ndash;150&deg;, Tilt Y: 40&deg;&ndash;140&deg;, Centre: X100 Y80) "
        "and a <b>2-second link-loss watchdog</b> that extinguishes the laser and holds position. While PC vision "
        "and firmware code were developed with internet and AI assistance, hardware interfacing, dual-rail power "
        "isolation, mechanical alignment, calibration, and bench fault isolation were engineered and verified "
        "end-to-end. An existing external dual-rail 5 V bench supply was used for testing and is not part of this submission."
    ))

    story.append(Spacer(1, 6))
    story.append(Paragraph("TABLE OF CONTENTS", FRONT_TITLE))
    story.append(HRFlowable(width="100%", thickness=1.0, color=colors.black, spaceBefore=0, spaceAfter=6))

    if toc_rows:
        t_data = [[
            Paragraph("<b>Section / Chapter</b>", TH),
            Paragraph("<b>Page</b>", ParagraphStyle("THRight", parent=TH, alignment=TA_RIGHT)),
        ]]
        for level, title, pg_str in toc_rows:
            st = TOC_CH if level == 1 else TOC_SEC
            t_data.append([Paragraph(title, st), Paragraph(pg_str, TOC_NUM)])
        toc_tbl = Table(t_data, colWidths=[CONTENT_W - 44, 44], repeatRows=1)
        toc_tbl.setStyle(TableStyle([
            ("LINEBELOW", (0, 0), (-1, 0), 0.9, colors.black),
            ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor("#CCCCCC")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 3),
            ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("TOPPADDING", (0, 0), (-1, -1), 0.7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0.7),
        ]))
        story.append(toc_tbl)

    # ==================== MAIN BODY START (Page 1) ====================
    story.append(PageBreak())
    story.append(SectionMarker("main_start", "MAIN", level=0))

    # -------------------- CHAPTER 1 --------------------
    story.extend(ch("CHAPTER 1: INTRODUCTION & SYSTEM CONCEPT", first_h2="1.1 Project Concept and Design Philosophy", first=True))
    story.append(p(
        "Pan-and-tilt laser aiming platforms combine real-time electromechanical actuation with high-level "
        "sensor processing. Rather than forcing a resource-constrained microcontroller to execute computer "
        "vision or running direct USB actuator cables to a workstation, this project implements a modular "
        "<b>\"PC = Brain, MCU = Muscle\"</b> architecture bridged wirelessly by an ESP32. The PC handles "
        "camera capture, target detection, and physical offset calibration, emitting simple ASCII target "
        "angles over Wi-Fi. The STM32F103C8T6 Blue Pill remains dedicated to deterministic PWM servo drive, "
        "transistor-based laser switching, physical travel clamping, and safety watchdog enforcement."
    ))

    story.extend(h2("1.2 Project Scope, Boundaries, and Engineering Credit"))
    story.append(p(
        "The submitted project deliverable is strictly the <b>Multi-Input Laser Turret</b>: the STM32 actuator "
        "unit, ESP32 wireless bridge, pan/tilt mechanical mount, and PC control/vision software. An existing "
        "external dual-rail 5 V bench power supply (common ground) was used during testing; power-supply "
        "design was <i>not</i> part of this submission. An HC-SR04 ultrasonic module was trialled early on "
        "and discarded in favour of geometric calibration at a known working distance, reducing payload and wiring. "
        "Furthermore, the Python vision/HUD scripts and C++ firmware were implemented with internet and AI "
        "assistance based on our system specifications; the core ECE contribution lies in hardware design, "
        "pin interfacing, power isolation, mechanical calibration, fault isolation, and live validation."
    ))

    # -------------------- CHAPTER 2 --------------------
    story.extend(ch("CHAPTER 2: ELECTRONIC ARCHITECTURE, INTERFACING & PROTOCOL", first_h2="2.1 Three-Tier Hardware Architecture"))
    story.append(p(
        "Figure 2.1 shows the hardware partitioning across the PC host, ESP32 SoftAP bridge, STM32 Blue Pill, "
        "actuators, and external 5 V bench rails. Keeping the ESP32 completely transparent allows the exact same "
        "command protocol to run over Wi-Fi TCP or a fallback CP2102 USB-to-UART adapter without modifying "
        "STM32 firmware."
    ))
    fig_arch = os.path.join(BASE_DIR, "fig_architecture.png")
    story.append(make_figure(fig_arch, "Figure 2.1: Three-Tier Electronic Architecture and Signal Flow", max_h=178))

    story.extend(h2("2.2 Electronic Interfacing, Pin Mapping, and Power Isolation"))
    story.append(p(
        "Only five operational STM32 GPIO pins are utilized (plus PA13/PA14 SWD for ST-Link flashing). "
        "Because STM32F103 pins output 3.3 V logic while the 650 nm laser module operates at 5 V, "
        "<font name='Consolas' size='10.5'>PA2</font> drives a <b>BC547 NPN low-side transistor switch</b> "
        "via a <b>1 k&Omega; base resistor</b> (emitter to common GND, collector to laser cathode, laser anode "
        "to actuator 5 V). Standard USB power measured only 4.80 V at ~0.7 A, which is insufficient for two "
        "servos plus the laser; therefore, separate 5 V logic and 5 V / 2 A actuator rails share a single "
        "common ground so motor current spikes never pass through the Blue Pill regulator. The Blue Pill "
        "must never be double-fed simultaneously from Header Pin 1 and ST-Link/USB 5 V."
    ))

    story.extend(make_table(
        "Table 2.1: Locked STM32 GPIO Allocation and 5-Pin Interface Header",
        ["STM32 Pin / Header", "Function / Signal", "Electrical Interface & Notes"],
        [
            ["PA1", "Servo X (Pan) PWM", "SG90 signal line; 544-2400 us pulse, clamped 50..150 deg (centre 100)."],
            ["PA0", "Servo Y (Tilt) PWM", "SG90 signal line; 544-2400 us pulse, clamped 40..140 deg (centre 80)."],
            ["PA2", "Laser ON/OFF (3.3 V)", "Via 1 kOhm resistor -> BC547 base; low-side switches 5 V laser load."],
            ["PA9 / PA10", "UART1 TX / RX (115200)", "Crossed to ESP32 UART0 (GPIO3 RX / GPIO1 TX) via Header Pins 4 & 3."],
            ["PA13 / PA14", "SWDIO / SWCLK", "Dedicated to ST-Link V2 flashing/debug only."],
            ["Header Pins 1, 2, 5", "Power & Common GND", "Pin 1: Fixed 5 V logic; Pin 2: 5 V/2 A actuator rail; Pin 5: Common GND."],
        ],
        [95, 115, CONTENT_W - 210],
    ))

    story.extend(h2("2.3 Wireless ESP32 Bridge and Safety Watchdog Protocol"))
    story.append(p(
        "The ESP32 runs in <b>AP-only mode</b> (<font name='Consolas' size='10.5'>TURRET_LINK</font>, fixed "
        "IP <font name='Consolas' size='10.5'>192.168.4.1</font>, TCP port <font name='Consolas' size='10.5'>8888</font>), "
        "eliminating hotspot credentials and subnet discovery delays; PC internet remains available via Bluetooth "
        "tethering. Upon connection, it sends <font name='Consolas' size='10.5'>TURRET_LINK_READY</font> and "
        "supports wireless <b>ArduinoOTA</b> updates on port 3232 (<font name='Consolas' size='10.5'>turret-bridge</font>). "
        "During normal tracking, the PC sends a 0.8 s heartbeat; if <b>2 seconds</b> elapse without a valid "
        "UART link command, the STM32 safety watchdog cuts the laser OFF and holds position (Table 2.2)."
    ))

    story.extend(make_table(
        "Table 2.2: Link Command Protocol (115200 baud, 8N1 ASCII)",
        ["Command", "Example", "STM32 Hardware Action"],
        [
            ["S&lt;pan&gt;,&lt;tilt&gt;\\n", "S110,60\\n", "Clamp angles to safe envelope, drive servos, turn laser ON, reset 2 s watchdog."],
            ["F\\n", "F\\n", "Turn laser OFF immediately and hold current servo angles (no auto-park/fold)."],
            ["H\\n", "H\\n", "Return firmware pin summary and limits over Serial1 -> TCP (does not feed watchdog)."],
        ],
        [95, 72, CONTENT_W - 167],
    ))

    story.extend(h2("2.4 System Schematic and Interface Diagram"))
    story.append(p(
        "Figure 2.2 shows the complete circuit schematic detailing the STM32 Blue Pill connections, "
        "12-pin female interface header allocation (Fixed 5 V VCC, Variable VCC, GND, ESP32 UART crossing, "
        "and servo PWM signals), and the BC547 + 1 k&Omega; low-side laser driver stage."
    ))
    schematic_jpg = os.path.join(REPO_DIR, "media", "diagrams", "turret-schematic.jpg")
    story.append(make_figure(schematic_jpg, "Figure 2.2: Complete Turret Circuit Schematic and Header Pin Allocation", max_h=245))

    # -------------------- CHAPTER 3 --------------------
    story.extend(ch("CHAPTER 3: MECHANICAL DESIGN, KINEMATICS & CALIBRATION", first_h2="3.1 Tilt-First Gimbal Geometry and Safe Working Envelope"))
    story.append(p(
        "The mechanical assembly uses a <b>tilt-first</b> kinematic chain: the Y (tilt) SG90 servo is bolted "
        "to the base (2.5 cm above floor), the X (pan) servo sits on the tilt bracket at (&minus;2.5, 0, +2.5) cm, "
        "and the laser mounts at (+2.5, 0, &minus;1.5) cm relative to pan—placing the laser tip at (0, 0, +1.0) cm "
        "directly above the tilt axis (Figure 3.1). Because the pan axis tilts with the bracket, azimuth and "
        "elevation are coupled. Physical clearance tests locked the safe travel envelope to <b>X: 50&deg;&ndash;150&deg;</b> "
        "(centre 100&deg;, &plusmn;50&deg; sweep) and <b>Y: 40&deg;&ndash;140&deg;</b> (centre 80&deg;); below Y = 40&deg;, "
        "the laser barrel dips into the lower servo mount and is occluded. Figure 3.2 shows the assembled prototype."
    ))

    fig_kin = os.path.join(BASE_DIR, "fig_kinematics.png")
    story.append(make_figure(fig_kin, "Figure 3.1: Tilt-First Mechanical Chain and Locked Safe Working Envelope", max_h=144))

    overview_jpg = os.path.join(REPO_DIR, "media", "photos", "01-turret-overview.jpg")
    story.append(make_figure(overview_jpg, "Figure 3.2: Assembled Hardware Prototype (Blue Pill, Dual SG90 Gimbal & Laser)", max_h=138))

    story.extend(h2("3.2 Physical Calibration and Parallax Compensation"))
    story.append(p(
        "In place of a depth sensor, the PC software maps normalized camera coordinates to a user-selected "
        "target distance (<font name='Consolas' size='10.5'>DISTANCE_CM</font>, default 90 cm; adjustable via "
        "<font name='Consolas' size='10.5'>N</font> or <font name='Consolas' size='10.5'>[ / ]</font>) using "
        "calibrated field-of-view half-angles (34&deg; H / 20&deg; V) and measured camera-to-laser mounting "
        "offsets (1 cm forward, 1 cm below). Because the portable rig shifts between setups, pressing "
        "<font name='Consolas' size='10.5'>R</font> in any mode engages <b>frame-centre calibration</b>: the "
        "laser turns ON and aims at the active camera's centre crosshair, allowing fine arrow-key trimming at a "
        "safe <b>8 deg/s</b> (clamped to &plusmn;10&deg;, with <font name='Consolas' size='10.5'>Z</font> to zero "
        "bias). Live hardware tests also calibrated directional sign inversions on the reversed mount "
        "(<font name='Consolas' size='10.5'>ENEMY_X_FLIP = -1</font>, <font name='Consolas' size='10.5'>ENEMY_Y_FLIP = -1</font>)."
    ))

    # -------------------- CHAPTER 4 --------------------
    story.extend(ch("CHAPTER 4: CONTROL MODES, FIRMWARE & SOFTWARE OVERVIEW", first_h2="4.1 Embedded Control Strategy (STM32 & ESP32)"))
    story.append(p(
        "Both embedded sketches (<font name='Consolas' size='10.5'>turret_main.ino</font> compiled via "
        "<font name='Consolas' size='10.5'>Arduino_STM32</font> ST-Link, final binary 27,244 B; and "
        "<font name='Consolas' size='10.5'>esp32_bridge.ino</font>) were generated with AI assistance to meet "
        "our hardware constraints. Key firmware mechanisms verified on the bench include:"
    ))
    story.append(b("<b>Sub-Degree Servo Drive:</b> Replaces 1&deg; integer <font name='Consolas' size='10.5'>write()</font> steps with a 5 ms microsecond interpolation loop (544&ndash;2400 &mu;s) using an 80% approach step and a 0.3&deg; (~3 &mu;s) minimum floor to overcome SG90 deadband stick-slip."))
    story.append(b("<b>Non-Blocking Telemetry &amp; Built-In Diagnostics:</b> Serial feedback is throttled to 100 ms on state change only (0 idle lines), avoiding ~20 ms UART stalls. USB commands (<font name='Consolas' size='10.5'>J0&ndash;J8</font>, <font name='Consolas' size='10.5'>C</font>, <font name='Consolas' size='10.5'>O</font>, <font name='Consolas' size='10.5'>Q</font>) run isolated single-axis sweeps and figure-8 checks."))
    story.append(b("<b>Transparent ESP32 Bridge:</b> Drains UART0 replies in 128-byte chunks over TCP, indicates client status via GPIO2 LED (200 ms connected / 1000 ms idle), and supports OTA updates."))

    story.extend(h2("4.2 PC Host Operating Modes and Controls"))
    story.append(p(
        "The Python/Pygame host (<font name='Consolas' size='10.5'>simulation/main.py</font>) runs MediaPipe "
        "landmark detection on a background thread and renders a DPI-aware tactical HUD with a gimbal pose scope. "
        "Three operating modes share a unified <font name='Consolas' size='10.5'>link_engage</font> state:"
    ))
    story.append(b("<b>Mode 1 (Manual + KEY [PROJ]):</b> Absolute USB HID analog stick (auto-centres on release) or arrow keys; <font name='Consolas' size='10.5'>Space</font> arms/disarms the laser. Pressing <font name='Consolas' size='10.5'>B</font> in KEY mode activates ballistic Projectile challenge with manual Distance (<font name='Consolas' size='10.5'>D</font>) and Speed (<font name='Consolas' size='10.5'>v0</font>) HUD buttons, auto-assigned drag/crosswind, and 2&times; laser blink on shoot-down."))
    story.append(b("<b>Mode 2 (User Camera):</b> Tracks operator via webcam using MediaPipe Hand (closed <b>FIST</b> arms laser) or Face orientation."))
    story.append(b("<b>Mode 3 (Target / Enemy Camera):</b> Tracks largest Hand, Face, or Body (torso centre from shoulders &amp; hips) on a front DroidCam/IP stream. Target loss sends <font name='Consolas' size='10.5'>F</font> and holds aim."))

    story.extend(make_table(
        "Table 4.1: Essential Operator Controls",
        ["Key", "Action", "Key", "Action"],
        [
            ["1 / 2 / 3", "Select Manual / Hand-Face / Enemy mode", "R / Z", "Frame-centre calibration trim / zero bias"],
            ["Space / F", "Manual arm toggle / force laser OFF + hold", "B / Enter", "Toggle KEY [PROJ] ballistic mode / fire shot"],
            ["T / G / C", "Cycle source / STICK-KEY / recentre", "N / [ / ]", "Enter distance (cm) / step +/-10 cm"],
        ],
        [68, 158, 68, CONTENT_W - 294],
    ))

    # -------------------- CHAPTER 5: DIGITAL TWIN --------------------
    story.extend(ch("CHAPTER 5: WOKWI DIGITAL TWIN & 3D BALLISTIC SIMULATION", first_h2="5.1 Upgraded Wokwi STM32 Circuit Architecture"))
    story.append(p(
        "To demonstrate full firmware execution, sensor integration, and 3D ballistic physics before engaging "
        "physical actuators, the project includes a synchronized Digital Twin inside "
        "<font name='Consolas' size='10.5'>digital_twin/</font>. While preserving the core physical pins "
        "(<font name='Consolas' size='10.5'>PA1</font> Pan, <font name='Consolas' size='10.5'>PA0</font> Tilt, "
        "<font name='Consolas' size='10.5'>PA2</font> Laser, <font name='Consolas' size='10.5'>PA9/PA10</font> UART1), "
        "the Wokwi Blue Pill rig adds dual 20&times;4 I2C LCDs (<font name='Consolas' size='10.5'>0x27</font> target "
        "guide and <font name='Consolas' size='10.5'>0x26</font> live servo telemetry), a 3.3 V analog joystick, "
        "bullet-speed potentiometer, HC-SR04 ultrasonic rangefinder, cannon trigger servo "
        "(<font name='Consolas' size='10.5'>PA8</font>), three hardware buttons, four status LEDs, and a "
        "pulse-blinking laser LED (Figure 5.1; Table 5.1)."
    ))
    fig_wokwi = os.path.join(REPO_DIR, "media", "diagrams", "digital-twin-wokwi-circuit.png")
    story.append(make_figure(fig_wokwi, "Figure 5.1: Upgraded Wokwi STM32 Digital Twin Schematic Layout (diagram.json)", max_h=168))

    story.extend(make_table(
        "Table 5.1: Wokwi Digital Twin Peripheral Mapping",
        ["Peripheral", "STM32 Pin(s)", "Role in Digital Twin Simulation"],
        [
            ["Pan / Tilt / Trigger Servos", "PA1 / PA0 / PA8", "Pan (50..150 deg), Tilt (40..140 deg), Cannon trigger (20 deg rest -> 75 deg pull)."],
            ["Blinking Laser LED", "PA2 -> 220 Ohm -> LED", "Pulse-blinks (460/240 ms) when armed; rapid 140 ms blink on shoot-down."],
            ["Analog Stick & Speed Pot", "PA3, PA4, PB1 / PB0 (3V3)", "Smooth quadratic+ramp manual aiming; SEL fires; pot tunes v0 (35..95 m/s)."],
            ["Dual 20x4 I2C LCDs", "PB6 (SCL) / PB7 (SDA)", "0x27 Enemy coords, wind W, SET PAN/TLT & MV arrows; 0x26 live angles & hits."],
            ["HC-SR04 & Control Buttons", "PB10, PB11 / PB5, PB8, PB9", "Ultrasonic range override (2..72 m); SHOOT (PB5), NEXT TGT (PB9), MAN/AUTO (PB8)."],
            ["4 Status LEDs", "PB12 / PB13 / PB14 / PB15", "Detected (Yellow), Shoot Down (Green), Out of Range (Orange), On-Target/Manual (Blue)."],
        ],
        [118, 118, CONTENT_W - 236],
    ))

    story.extend(h2("5.2 3D Quadratic Air Drag, Crosswind & Synchronized Dashboard"))
    story.append(p(
        "Both the STM32 firmware (<font name='Consolas' size='10.5'>src/main.cpp</font>) and the 60 FPS Python "
        "Dashboard (<font name='Consolas' size='10.5'>dashboard/dashboard.py</font>) start in <b>Manual Mode</b> "
        "with one static target active at a time. Each target assigns quadratic air drag "
        "(<font name='Consolas' size='10.5'>k_d</font>) and sideways crosswind (<font name='Consolas' size='10.5'>W_x</font>), "
        "requiring both upward elevation lead and lateral wind lead rather than straight line-of-sight aiming. "
        "The dashboard mirrors the 23-field <font name='Consolas' size='10.5'>MCU,...</font> telemetry stream across "
        "three synchronized views (2.5D Battlefield, Top-Down Radar, and Wide Side Elevation, Figure 5.2), while "
        "<font name='Consolas' size='10.5'>PB8</font> / <font name='Consolas' size='10.5'>M</font> toggles hands-off "
        "Auto Mode. The same 3D drag-and-crosswind challenge is replicated on the real physical turret via "
        "Mode 1 <font name='Consolas' size='10.5'>KEY [PROJ]</font>."
    ))
    fig_dash = os.path.join(REPO_DIR, "media", "diagrams", "digital-twin-dashboard.jpg")
    story.append(make_figure(fig_dash, "Figure 5.2: 60 FPS Python 3D Ballistic Digital Twin Dashboard (Wind-Curved Arc & Radar)", max_h=162))

    # -------------------- CHAPTER 6 --------------------
    story.extend(ch("CHAPTER 6: TESTING, FAULT DIAGNOSIS & DEMONSTRATION SEQUENCE", first_h2="6.1 Bench Verification Matrix"))
    story.append(p(
        "Subsystems were validated progressively from power rails and ST-Link flashing to CP2102 wired "
        "UART, full Wi-Fi SoftAP operation, OTA updates, Digital Twin simulation, and continuous figure-8 laser traces (Table 6.1)."
    ))

    story.extend(make_table(
        "Table 6.1: Bench & Simulation Verification Results",
        ["Verification Test", "Condition / Method", "Result"],
        [
            ["Dual-Rail Supply & USB Check", "External 5 V logic + 5 V/2 A actuator rails vs. USB", "PASS (USB 4.80 V/0.7 A insufficient; external rails stable)"],
            ["STM32 Flash & Travel Clamps", "ST-Link V2 flash (27,244 B); C->X100 Y80; limits", "PASS (X50..150, Y40..140 enforced; no collisions)"],
            ["2 s Watchdog & Release (F)", "Engage S, drop link for 2 s; send F", "PASS (laser OFF at 2 s; gimbal holds position)"],
            ["ESP32 SoftAP & TCP->UART", "PC on TURRET_LINK (192.168.4.1:8888); H & S cmds", "PASS (96-99% signal; TURRET_LINK_READY + 494 B reply)"],
            ["ArduinoOTA Wireless Flash", "OTA upload over port 3232", "PASS (100% update without opening enclosure)"],
            ["Smooth Motion & Kinematics", "J7/J8 figure-8 loops; kinematics.py self-test", "PASS (smooth trace, zero dot-dot stepping)"],
            ["Wokwi 3D Digital Twin", "PlatformIO bluepill_f103c8 build + RK4 crosswind solver", "PASS (Flash 70.1%, RAM 11.6%; 0.092 m 3D hit error)"],
        ],
        [125, 165, CONTENT_W - 290],
    ))

    story.extend(h2("6.2 Hardware and Electrical Fault Diagnosis Log"))
    story.append(p(
        "Systematic bench troubleshooting resolved key physical, electrical, and calibration faults "
        "documented in Table 6.2."
    ))

    story.extend(make_table(
        "Table 6.2: Fault Diagnosis and Resolution Log",
        ["Observed Fault", "Diagnostic Isolation & Root Cause", "Verified Fix"],
        [
            ["Tilt judder & stepped 'dot-dot' laser trace",
             "J1-J4 sweeps + physical X/Y servo body swap proved fault did not follow a servo (loose horn/spline); rail check ruled out brown-out; code showed 1-deg write() + 20 ms Serial stall.",
             "Refitted servo horns; upgraded to 5 ms sub-degree interpolation with 0.3 deg floor & 100 ms throttled reporting."],
            ["ESP32 failed to boot on power-on",
             "Manual EN tap & OTA reboot succeeded; missing EN power-on-reset RC network + earlier SD1/SD0 short & wrong GND.",
             "Cleared SD1/SD0 short & GND; specified 10 kOhm pull-up + 100 nF EN->GND RC circuit."],
            ["Intermittent laser dropout at idle",
             "Continuity check found loose PA2 -> 1 kOhm -> BC547 base jumper after rewiring.",
             "Reseated base driver lead; laser held stably ON >18 s idle."],
            ["Help reply (H) truncated at ~363 B",
             "Per-byte Serial1.printf debug on ESP32 starved 115200 UART0 RX during bursts.",
             "Removed per-byte prints; chunked UART->TCP writes to 128 B (full 494 B intact)."],
            ["X servo jammed near 0 deg in R mode",
             "55 deg/s trim drove X to end-stop, breaking an internal servo solder joint.",
             "Re-soldered internal servo joint; limited R trim to 8 deg/s (+/-10 deg) with Z zero key."],
            ["BODY mode false locks on objects",
             "0.30 Pose Lite confidence locked onto furniture/clutter.",
             "Raised confidence to 0.65 with >=10/33 landmarks, >=3/4 torso, area >=4%, & 2-frame guards."],
        ],
        [105, 175, CONTENT_W - 280],
    ))

    story.extend(h2("6.3 Live Project Demonstration Sequence (Digital Simulation to Physical Rig)"))
    story.append(p(
        "To present both the theoretical physics model and real electromechanical execution clearly during "
        "evaluation, the system is demonstrated in a structured <b>five-stage progression</b>—starting with "
        "the full Digital Twin simulation and transitioning directly onto the wireless physical turret across "
        "all real-world control modes (Table 6.3):"
    ))

    story.extend(make_table(
        "Table 6.3: Step-by-Step Evaluation Demonstration Sequence",
        ["Stage", "Platform / Mode", "Sequential Actions & Live Proof Points"],
        [
            ["1. Digital Twin Simulation",
             "Wokwi STM32 + 3D Dashboard\n(digital_twin/)",
             "Launch Wokwi circuit + 60 FPS dashboard (both boot in Manual Mode). Show LCD 0x27 enemy coords, crosswind W, and SET PAN/TLT guide + blinking PA2 laser LED. Aim joystick into wind & above target, fire PA8 trigger to view curved cyan arc hitting target, then press PB8/M for Auto Mode hands-off engagement."],
            ["2. Wireless Rig & Safety Bring-Up",
             "Physical PSU + ESP32 AP + STM32",
             "Power external dual-rail 5 V supply, connect PC to TURRET_LINK (192.168.4.1:8888), launch simulation/main.py. Verify R frame-centre alignment, F hold-release, and 2-second link-loss watchdog laser shutoff."],
            ["3. Real Turret — Mode 1 (Stick & KEY [PROJ])",
             "Mode 1: STICK -> KEY [PROJ]\n(Keys 1, G, B)",
             "First demonstrate Stick Mode (analog gamepad stick + Space arming) moving physical X/Y servos smoothly. Then press G & B for KEY [PROJ] Projectile Mode: manually set Distance/Speed on HUD, aim physical laser sideways & upward onto Point B under auto drag/wind, press Enter to fire (2x laser blink on shoot-down)."],
            ["4. Real Turret — Mode 2 (Face & Hand Tracking)",
             "Mode 2: FACE -> HAND\n(Keys 2, T)",
             "Switch to Mode 2 on user webcam: demonstrate closed-loop Face Following (turret mirrors head yaw/pitch smoothly). Press T for Hand Tracking: show palm steering and closed FIST gesture arming the real laser (open hand drops laser safely)."],
            ["5. Real Turret — Mode 3 (Autonomous Enemy Lock)",
             "Mode 3: HAND -> FACE -> BODY\n(Keys 3, T)",
             "Switch to front target camera (ENEMY TRACK): cycle T through Hand, Face, and wide Torso (BODY) lock. Step out of frame to prove F safe release and last-aim position hold."],
        ],
        [92, 118, CONTENT_W - 210],
    ))

    # -------------------- CHAPTER 7 --------------------
    story.extend(ch("CHAPTER 7: CONCLUSION, FUTURE SCOPE & LINKS", first_h2="7.1 Conclusion"))
    story.append(p(
        "The <b>Multi-Input Laser Turret</b> unites PC vision, a 3D ballistic Digital Twin, transparent ESP32 "
        "SoftAP networking, and deterministic STM32 actuation inside a hard safety envelope "
        "(X: 50&deg;&ndash;150&deg;, Y: 40&deg;&ndash;140&deg;) with 5 ms sub-degree PWM motion and 2 s watchdog shutdown."
    ))

    story.extend(h2("7.2 Future Scope"))
    story.append(b("<b>Autonomous Range Sensing:</b> Add a VL53L0X/VL53L1X Time-of-Flight sensor to automate target distance."))
    story.append(b("<b>Face-ID Alignment:</b> Add 5-point landmark alignment to enable the parked ArcFace module (<font name='Consolas' size='10'>face_ai.py</font>)."))
    story.append(b("<b>Enclosure Upgrade:</b> Fabricate a rigid 3D-printed mount with panel-mounted EN/BOOT switches and status LEDs."))

    story.extend(h2("7.3 Project Links and References"))
    story.append(b("<b>GitHub &amp; Demo:</b> <font name='Consolas' size='9.5'>https://github.com/forgeVII/laser_turret</font> &nbsp;|&nbsp; <font name='Consolas' size='9.5'>https://youtube.com/shorts/UFWoeOp6Qgk</font>", BULLET_LEFT))
    story.append(b("<b>Portfolio &amp; Refs:</b> <font name='Consolas' size='9.5'>https://forgevii.github.io</font> &mdash; [1] STMicroelectronics <i>STM32F103C8T6</i>; [2] Espressif <i>ESP32 TRM</i>; [3] Google <i>MediaPipe</i>.", BULLET_LEFT))

    return story


# ---------------------------------------------------------------------------
# Two-Pass Document Builder (Exact TOC + Roman Frontmatter / Arabic Body)
# ---------------------------------------------------------------------------
class ReportDocTemplate(BaseDocTemplate):
    def __init__(self, filename, collector=None, front_pages=1, **kwargs):
        super().__init__(filename, **kwargs)
        self.collector = collector
        self.front_pages = front_pages

    def afterFlowable(self, flowable):
        if self.collector is None:
            return
        pg = self.page
        if isinstance(flowable, SectionMarker):
            if flowable.kind == "main_start":
                self.collector["front_pages"] = pg - 1
            elif flowable.kind == "toc":
                self.collector["toc"].append((flowable.level, flowable.title, pg))
        toc_info = getattr(flowable, "_toc_info", None)
        if toc_info is not None:
            lvl, title = toc_info
            self.collector["toc"].append((lvl, title, pg))


def make_page_decorator(front_pages_getter):
    def on_page(canvas, doc):
        canvas.saveState()
        w, _ = A4
        pg = doc.page
        fp = front_pages_getter()

        # Clean footer page number only (no top running header)
        canvas.setFont("TNR", 10.5)
        canvas.setFillColor(colors.black)
        label = to_roman(pg) if pg <= fp else str(pg - fp)
        canvas.drawCentredString(w / 2.0, 0.58 * inch, label)
        canvas.restoreState()

    return on_page


def build_pdf():
    frame = Frame(
        inch, inch,
        A4[0] - 2 * inch, A4[1] - 2 * inch,
        leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0,
        id="normal",
    )

    collector = {"front_pages": 1, "toc": []}
    pass1_path = os.path.join(BASE_DIR, "_pass1_tmp.pdf")
    doc1 = ReportDocTemplate(
        pass1_path,
        collector=collector,
        pagesize=A4,
        leftMargin=inch,
        rightMargin=inch,
        topMargin=inch,
        bottomMargin=inch,
    )
    doc1.addPageTemplates([PageTemplate(id="All", frames=[frame])])
    doc1.build(build_story())

    fp = collector["front_pages"]

    def fmt_pg(raw_pg):
        return to_roman(raw_pg) if raw_pg <= fp else str(raw_pg - fp)

    toc_rows = [(lvl, title, fmt_pg(pg)) for (lvl, title, pg) in collector["toc"]]

    doc2 = ReportDocTemplate(
        OUT_PDF,
        collector=None,
        front_pages=fp,
        pagesize=A4,
        leftMargin=inch,
        rightMargin=inch,
        topMargin=inch,
        bottomMargin=inch,
        title="Multi-Input Laser Turret - 5th Semester Project Report",
        author="Harish Chand (forgeVII)",
    )
    on_page = make_page_decorator(lambda: fp)
    doc2.addPageTemplates([PageTemplate(id="All", frames=[frame], onPage=on_page)])
    doc2.build(build_story(toc_rows=toc_rows))

    if os.path.exists(pass1_path):
        os.remove(pass1_path)

    print(f"Generated: {OUT_PDF} (front_pages={fp})")


if __name__ == "__main__":
    build_pdf()
