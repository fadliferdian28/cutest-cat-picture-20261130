import math
import struct
import sys
import zlib


WIDTH = 1024
HEIGHT = 1024


def clamp(value, low=0, high=255):
    if value < low:
        return low
    if value > high:
        return high
    return value


def mix(color_a, color_b, amount):
    amount = clamp(amount, 0.0, 1.0)
    inverse = 1.0 - amount
    return (
        clamp(int(color_a[0] * inverse + color_b[0] * amount + 0.5)),
        clamp(int(color_a[1] * inverse + color_b[1] * amount + 0.5)),
        clamp(int(color_a[2] * inverse + color_b[2] * amount + 0.5)),
    )


def brighten(color, amount):
    return (
        clamp(color[0] + amount),
        clamp(color[1] + amount),
        clamp(color[2] + amount),
    )


class Canvas:
    __slots__ = ("rows",)

    def __init__(self, width, height):
        self.rows = [bytearray(width * 3) for _ in range(height)]

    def span(self, y, x0, x1, color, alpha=255):
        if x1 <= x0 or y < 0 or y >= HEIGHT:
            return
        if x0 < 0:
            x0 = 0
        if x1 > WIDTH:
            x1 = WIDTH
        start = x0 * 3
        stop = x1 * 3
        if alpha >= 255:
            self.rows[y][start:stop] = bytes(color) * (x1 - x0)
            return
        red, green, blue = color
        inverse = 255 - alpha
        row = self.rows[y]
        for offset in range(start, stop, 3):
            row[offset] = (row[offset] * inverse + red * alpha) // 255
            row[offset + 1] = (row[offset + 1] * inverse + green * alpha) // 255
            row[offset + 2] = (row[offset + 2] * inverse + blue * alpha) // 255

    def pixel(self, x, y, color, alpha=255):
        if x < 0 or x >= WIDTH or y < 0 or y >= HEIGHT or alpha <= 0:
            return
        offset = x * 3
        row = self.rows[y]
        if alpha >= 255:
            row[offset] = color[0]
            row[offset + 1] = color[1]
            row[offset + 2] = color[2]
            return
        inverse = 255 - alpha
        row[offset] = (row[offset] * inverse + color[0] * alpha) // 255
        row[offset + 1] = (row[offset + 1] * inverse + color[1] * alpha) // 255
        row[offset + 2] = (row[offset + 2] * inverse + color[2] * alpha) // 255


def ellipse(canvas, cx, cy, rx, ry, color, alpha=255, soft=0.0):
    if rx <= 0 or ry <= 0:
        return
    y_start = max(0, int(cy - ry - soft - 1))
    y_end = min(HEIGHT - 1, int(cy + ry + soft + 1))
    for y in range(y_start, y_end + 1):
        dy = (y + 0.5 - cy) / ry
        if dy <= -1.0 or dy >= 1.0:
            continue
        half_width = rx * math.sqrt(1.0 - dy * dy)
        inner = max(0.0, half_width - soft)
        x0 = int(math.ceil(cx - inner - 0.5))
        x1 = int(math.ceil(cx + inner - 0.5))
        if x1 > x0:
            canvas.span(y, x0, x1, color, alpha)
        if soft <= 0.0:
            continue
        edge_start = max(0, int(cx - half_width - 1))
        edge_end = min(WIDTH - 1, int(cx + half_width + 1))
        for x in range(edge_start, edge_end + 1):
            distance = half_width - abs(x + 0.5 - cx)
            if 0.0 < distance < soft:
                t = distance / soft
                edge_alpha = alpha * t * t * (3.0 - 2.0 * t)
                canvas.pixel(x, y, color, int(edge_alpha + 0.5))


def polygon(canvas, points, color, alpha=255, shade=None):
    pts = [(int(round(x)), int(round(y))) for x, y in points]
    y_min = max(0, min(y for _, y in pts))
    y_max = min(HEIGHT - 1, max(y for _, y in pts))
    count = len(pts)
    for y in range(y_min, y_max + 1):
        sample_y = y + 0.5
        crossings = []
        for index in range(count):
            x0, y0 = pts[index]
            x1, y1 = pts[(index + 1) % count]
            if y0 == y1:
                continue
            if (y0 <= sample_y < y1) or (y1 <= sample_y < y0):
                crossings.append(x0 + (sample_y - y0) * (x1 - x0) / (y1 - y0))
        if len(crossings) < 2:
            continue
        crossings.sort()
        for pair in range(0, len(crossings) - 1, 2):
            left = int(math.ceil(crossings[pair] - 0.5))
            right = int(math.ceil(crossings[pair + 1] - 0.5))
            row_color = shade(y, (left + right) // 2) if shade else color
            canvas.span(y, left, right, row_color, alpha)


def stroke(canvas, x0, y0, x1, y1, width, color, alpha=255):
    dx = x1 - x0
    dy = y1 - y0
    length = math.sqrt(dx * dx + dy * dy)
    if length < 0.001:
        return
    nx = -dy / length * width * 0.5
    ny = dx / length * width * 0.5
    polygon(
        canvas,
        [
            (x0 + nx, y0 + ny),
            (x1 + nx, y1 + ny),
            (x1 - nx, y1 - ny),
            (x0 - nx, y0 - ny),
        ],
        color,
        alpha,
    )


def background(canvas):
    top = (255, 248, 233)
    bottom = (246, 228, 202)
    for y in range(HEIGHT):
        ny = (y - 470.0) / 620.0
        base = mix(top, bottom, clamp((y - 80.0) / 1020.0, 0.0, 1.0))
        row = canvas.rows[y]
        for x in range(0, WIDTH, 4):
            nx = (x + 2.0 - 512.0) / 640.0
            glow = max(0.0, 1.0 - (nx * nx * 0.95 + ny * ny * 1.20))
            glow = glow * glow
            vignette = max(0.0, nx * nx + ny * ny - 0.62)
            color = (
                clamp(int(base[0] + 12.0 * glow - 78.0 * vignette + 0.5)),
                clamp(int(base[1] + 9.0 * glow - 66.0 * vignette + 0.5)),
                clamp(int(base[2] + 5.0 * glow - 52.0 * vignette + 0.5)),
            )
            row[x * 3 : (x + 4) * 3] = bytes(color) * 4


def draw_shadow(canvas):
    ellipse(canvas, 512, 884, 338, 68, (190, 151, 116), 34, soft=26)
    ellipse(canvas, 512, 892, 274, 38, (166, 125, 94), 46, soft=16)


def draw_box_back(canvas):
    polygon(
        canvas,
        [(164, 552), (326, 478), (414, 568), (252, 650)],
        (211, 165, 116),
    )
    polygon(
        canvas,
        [(860, 552), (698, 478), (610, 568), (772, 650)],
        (196, 148, 103),
    )
    polygon(
        canvas,
        [(252, 650), (414, 568), (610, 568), (772, 650)],
        (188, 137, 96),
    )
    ellipse(canvas, 512, 645, 286, 126, (101, 69, 51), 255, soft=4)
    ellipse(canvas, 512, 622, 264, 101, (121, 82, 57), 255, soft=5)
    polygon(
        canvas,
        [(185, 550), (326, 488), (393, 567), (257, 631)],
        (229, 185, 135),
        100,
    )
    polygon(
        canvas,
        [(839, 550), (698, 488), (631, 567), (767, 631)],
        (220, 175, 127),
        80,
    )


def draw_cat(canvas):
    # Body tucked into the opening.
    ellipse(canvas, 512, 704, 178, 166, (229, 148, 88), 255, soft=3)
    ellipse(canvas, 512, 716, 132, 144, (255, 229, 193), 255, soft=5)
    polygon(canvas, [(370, 682), (340, 742), (408, 714)], (235, 157, 94))
    polygon(canvas, [(654, 682), (684, 742), (616, 714)], (228, 149, 88))

    # Ears, placed behind the fluffy head.
    polygon(
        canvas,
        [(350, 234), (304, 396), (462, 366)],
        (222, 137, 76),
    )
    polygon(
        canvas,
        [(674, 234), (720, 396), (562, 366)],
        (214, 129, 71),
    )
    polygon(
        canvas,
        [(357, 286), (332, 375), (419, 358)],
        (244, 160, 151),
    )
    polygon(
        canvas,
        [(667, 286), (692, 375), (605, 358)],
        (239, 151, 143),
    )
    ellipse(canvas, 365, 344, 20, 38, (255, 190, 176), 110, soft=9)
    ellipse(canvas, 659, 344, 20, 38, (255, 185, 172), 95, soft=9)

    # Soft fur spikes around the head silhouette.
    tufts = [
        [(383, 345), (394, 283), (404, 281), (444, 333)],
        [(453, 319), (471, 259), (481, 257), (510, 322)],
        [(526, 318), (558, 266), (568, 268), (578, 341)],
        [(589, 338), (632, 287), (642, 291), (636, 367)],
        [(321, 430), (278, 410), (335, 483)],
        [(313, 493), (267, 497), (327, 545)],
        [(322, 560), (284, 588), (352, 606)],
        [(703, 430), (746, 410), (689, 483)],
        [(711, 493), (757, 497), (697, 545)],
        [(702, 560), (740, 588), (672, 606)],
        [(405, 650), (392, 694), (460, 667)],
        [(619, 650), (632, 694), (564, 667)],
    ]
    for index, points in enumerate(tufts):
        polygon(canvas, points, (233, 149, 88), 200 if index < 4 else 255)

    # Main head and cheeks.
    ellipse(canvas, 512, 472, 202, 184, (236, 153, 90), 255, soft=3)
    ellipse(canvas, 351, 536, 96, 91, (237, 157, 94), 255, soft=3)
    ellipse(canvas, 673, 536, 96, 91, (231, 149, 89), 255, soft=3)
    ellipse(canvas, 512, 355, 146, 64, (244, 169, 104), 255, soft=4)
    ellipse(canvas, 423, 369, 83, 67, (247, 176, 111), 130, soft=18)
    ellipse(canvas, 512, 628, 112, 55, (232, 149, 88), 255, soft=4)

    # Cream mask around the eyes and muzzle.
    ellipse(canvas, 430, 505, 88, 98, (255, 239, 213), 255, soft=7)
    ellipse(canvas, 594, 505, 88, 98, (255, 237, 210), 255, soft=7)
    ellipse(canvas, 512, 574, 106, 77, (255, 244, 222), 255, soft=7)
    ellipse(canvas, 512, 641, 70, 36, (255, 240, 214), 255, soft=6)
    ellipse(canvas, 512, 454, 34, 22, (255, 232, 198), 135, soft=12)

    # Gentle tabby markings on the forehead and outer cheeks.
    stroke(canvas, 449, 371, 430, 421, 15, (199, 115, 66), 150)
    stroke(canvas, 512, 354, 512, 416, 16, (195, 111, 63), 155)
    stroke(canvas, 575, 371, 594, 421, 15, (193, 110, 63), 150)
    stroke(canvas, 317, 523, 360, 531, 12, (195, 113, 66), 115)
    stroke(canvas, 320, 553, 362, 557, 10, (195, 113, 66), 100)
    stroke(canvas, 707, 523, 664, 531, 12, (191, 110, 64), 105)
    stroke(canvas, 704, 553, 662, 557, 10, (191, 110, 64), 95)

    # Big glossy eyes.
    for eye_x, iris_x in ((434, 431), (590, 593)):
        ellipse(canvas, eye_x, 490, 47, 59, (83, 52, 46), 255, soft=2)
        ellipse(canvas, iris_x, 499, 37, 47, (137, 87, 55), 255, soft=2)
        ellipse(canvas, eye_x, 503, 27, 38, (49, 31, 30), 255, soft=2)
        ellipse(canvas, eye_x - 13, 470, 13, 15, (255, 252, 239), 255, soft=1.5)
        ellipse(canvas, eye_x + 15, 510, 7, 8, (255, 245, 222), 230, soft=1)
        stroke(canvas, eye_x - 36, 457, eye_x + 27, 443, 8, (142, 88, 61), 125)

    # Blush, whisker roots, and pink nose.
    ellipse(canvas, 373, 564, 45, 23, (244, 145, 145), 92, soft=10)
    ellipse(canvas, 651, 564, 45, 23, (244, 140, 141), 88, soft=10)
    for dot_x, dot_y in ((359, 558), (377, 564), (392, 557), (632, 557), (648, 564), (666, 558)):
        ellipse(canvas, dot_x, dot_y, 3, 3, (228, 119, 122), 90, soft=1)
    polygon(
        canvas,
        [(512, 550), (491, 544), (497, 558), (527, 558), (533, 544)],
        (232, 127, 132),
    )
    ellipse(canvas, 507, 548, 7, 3, (255, 190, 187), 180, soft=1)

    # Mid-yawn mouth.
    stroke(canvas, 512, 557, 489, 590, 5, (139, 88, 72), 190)
    stroke(canvas, 512, 557, 535, 590, 5, (139, 88, 72), 190)
    ellipse(canvas, 512, 621, 34, 47, (92, 48, 55), 255, soft=2)
    ellipse(canvas, 512, 640, 25, 24, (238, 128, 140), 255, soft=2)
    stroke(canvas, 501, 629, 523, 634, 3, (197, 88, 102), 100)
    ellipse(canvas, 507, 591, 10, 4, (255, 249, 232), 180, soft=1)

    # Whiskers: a soft under-stroke and a crisp top stroke.
    whiskers = [
        (398, 555, 300, 527),
        (395, 574, 288, 576),
        (402, 591, 311, 637),
        (626, 555, 724, 527),
        (629, 574, 736, 576),
        (622, 591, 713, 637),
    ]
    for x0, y0, x1, y1 in whiskers:
        stroke(canvas, x0, y0, x1, y1, 8, (255, 247, 226), 90)
        stroke(canvas, x0, y0, x1, y1, 3, (158, 103, 77), 195)

    # A final warm caress of light on the crown.
    ellipse(canvas, 430, 363, 105, 58, (255, 210, 154), 48, soft=24)


def draw_box_front(canvas):
    def front_shade(y, x):
        t = clamp((y - 700.0) / 196.0, 0.0, 1.0)
        color = mix((216, 168, 118), (184, 131, 87), t)
        light = clamp(1.0 - abs(x - 438.0) / 470.0, 0.0, 1.0)
        return brighten(color, int(8 * light))

    polygon(
        canvas,
        [(225, 660), (799, 660), (770, 715), (254, 715)],
        (226, 181, 132),
    )
    polygon(
        canvas,
        [(225, 660), (254, 715), (282, 890), (210, 852)],
        (178, 126, 83),
    )
    polygon(
        canvas,
        [(799, 660), (770, 715), (742, 890), (814, 852)],
        (170, 118, 78),
    )
    polygon(
        canvas,
        [(254, 705), (770, 705), (742, 890), (282, 890)],
        (200, 149, 101),
        shade=front_shade,
    )
    polygon(
        canvas,
        [(225, 660), (799, 660), (770, 681), (250, 681)],
        (238, 195, 146),
    )
    polygon(
        canvas,
        [(250, 681), (770, 681), (766, 699), (253, 699)],
        (203, 153, 105),
    )
    polygon(
        canvas,
        [(282, 872), (742, 872), (750, 892), (274, 892)],
        (154, 105, 71),
        150,
    )
    stroke(canvas, 252, 688, 768, 688, 3, (250, 214, 166), 115)

    # Sparse cardboard fibres: texture without adding objects.
    for index, y in enumerate((731, 756, 783, 810, 838, 861)):
        left = 292 + (index % 2) * 34
        right = 724 - (index % 3) * 41
        stroke(canvas, left, y, right, y + 1, 2, (238, 198, 150), 38)
    for index in range(9):
        x = 316 + index * 48
        stroke(canvas, x, 715, x + 2, 888, 2, (163, 112, 76), 24)


def draw_paws(canvas):
    for center_x, flip in ((339, -1), (685, 1)):
        ellipse(canvas, center_x, 722, 65, 53, (235, 154, 94), 255, soft=3)
        ellipse(canvas, center_x - 2, 709, 52, 36, (245, 172, 110), 150, soft=12)
        for offset, toe_y in ((-28, 748), (0, 755), (28, 748)):
            ellipse(
                canvas,
                center_x + offset,
                toe_y,
                18,
                16,
                (255, 231, 201),
                255,
                soft=2,
            )
        for offset in (-14, 14):
            stroke(
                canvas,
                center_x + offset,
                735,
                center_x + offset + flip * 2,
                769,
                3,
                (180, 111, 71),
                105,
            )
        ellipse(canvas, center_x - 18, 697, 20, 11, (255, 202, 150), 85, soft=8)


def render():
    canvas = Canvas(WIDTH, HEIGHT)
    background(canvas)
    draw_shadow(canvas)
    draw_box_back(canvas)
    draw_cat(canvas)
    draw_box_front(canvas)
    draw_paws(canvas)
    return canvas.rows


def png_chunk(kind, data):
    return (
        struct.pack(">I", len(data))
        + kind
        + data
        + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    )


def write_png(path, rows):
    header = struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + bytes(row) for row in rows)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + png_chunk(b"IHDR", header)
        + png_chunk(b"IDAT", zlib.compress(raw, 9))
        + png_chunk(b"IEND", b"")
    )
    with open(path, "wb") as output:
        output.write(png)


def main():
    output_path = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    write_png(output_path, render())


if __name__ == "__main__":
    main()
