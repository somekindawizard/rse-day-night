# Offline light-map builder + night preview for a map, from pee data.
import json, struct, sys, os, math
sys.path.insert(0, os.path.dirname(__file__))
import render_map as RM
PEE = RM.PEE

def layout(layout_id):
    return [l for l in json.load(open(PEE + "/data/layouts/layouts.json"))["layouts"] if l.get("id") == layout_id][0]

def load_rgb(png):
    w, h, rows = None, None, None
    import zlib
    b = open(png, "rb").read(); i = 8; idat = b""
    while i < len(b):
        n, t = struct.unpack(">I4s", b[i:i+8]); d = b[i+8:i+8+n]; i += 12 + n
        if t == b"IHDR": w, h = struct.unpack(">II", d[:8])
        elif t == b"IDAT": idat += d
    raw = zlib.decompress(idat); st = w * 3
    out = bytearray(); k = 0
    for y in range(h):
        assert raw[k] == 0; out += raw[k+1:k+1+st]; k += 1 + st
    return w, h, out

def glassy(c):
    r, g, b = c
    return b >= 170 and b - r >= 40 and g >= 140 and (r + g + b) / 3 >= 150

def candidates(layout_id, png):
    L = layout(layout_id); W, H = L["width"], L["height"]
    blk = open(PEE + "/" + L["blockdata_filepath"], "rb").read()
    w, h, rgb = load_rgb(png)
    solid = [(struct.unpack_from("<H", blk, i*2)[0] >> 10) & 3 for i in range(W*H)]
    hist = {}
    for y in range(h):
        for x in range(w):
            if not solid[(y // 16) * W + x // 16]: continue
            o = (y*w + x)*3; c = tuple(rgb[o:o+3])
            if glassy(c): hist[c] = hist.get(c, 0) + 1
    return hist

if __name__ == "__main__":
    for t in sys.argv[1:]:
        n = t.lower()
        hist = candidates("LAYOUT_" + t, os.path.join(os.environ.get("BUILD_DIR", "build"), "maps", "%s.png" % n))
        print(n, sorted(hist.items(), key=lambda kv: -kv[1])[:10])

def box_blur(m, w, h, r):
    out = [0.0] * (w*h)
    for y in range(h):  # horizontal
        acc = 0.0; row = y*w
        for x in range(-r, w + r):
            if x + r < w and x + r >= 0: acc += m[row + x + r] if x + r < w else 0
            if 0 <= x < w: out[row + x] = acc / (2*r + 1)
            if x - r >= 0: acc -= m[row + x - r]
    res = [0.0] * (w*h)
    for x in range(w):
        acc = 0.0
        for y in range(-r, h + r):
            if 0 <= y + r < h: acc += out[(y + r)*w + x]
            if 0 <= y < h: res[y*w + x] = acc / (2*r + 1)
            if y - r >= 0: acc -= out[(y - r)*w + x]
    return res

def emissive(layout_id, png, keys, solid_only=True, mids=None):
    L = layout(layout_id); W, H = L["width"], L["height"]
    blk = open(PEE + "/" + L["blockdata_filepath"], "rb").read()
    w, h, rgb = load_rgb(png)
    cells = [struct.unpack_from("<H", blk, i*2)[0] for i in range(W*H)]
    em = [0.0] * (w*h)
    cover = [0] * (W*H)
    for y in range(h):
        for x in range(w):
            o = (y*w + x)*3
            if tuple(rgb[o:o+3]) in keys: cover[(y // 16)*W + x // 16] += 1
    for y in range(h):
        for x in range(w):
            cell = cells[(y // 16)*W + x // 16]
            if solid_only and not (cell >> 10) & 3: continue
            mid = cell & 0x3ff
            if mids is not None and mid < 0x200 and mid not in mids: continue
            if mid in EXCLUDE.get(L['secondary_tileset'], ()): continue
            if cover[(y // 16)*W + x // 16] > 150: continue  # roof/wall, not a window
            o = (y*w + x)*3
            if tuple(rgb[o:o+3]) in keys: em[y*w + x] = 1.0
    return w, h, rgb, em, cells, W

def preview(layout_id, png, out, keys, lamps=(), mids=None):
    w, h, rgb, em, cells, W = emissive(layout_id, png, keys, mids=mids)
    spill = box_blur(box_blur(em, w, h, 3), w, h, 3)
    lamp = [0.0]*(w*h)
    for (mx, my) in lamps:
        cx, cy = mx*16 + 7, my*16 + 3
        for y in range(max(0, cy-34), min(h, cy+35)):
            for x in range(max(0, cx-34), min(w, cx+35)):
                d = math.hypot(x-cx, y-cy)/34
                if d < 1: lamp[y*w+x] += (1-d)**2
    o = bytearray(w*h*3)
    mul = (0.42, 0.50, 0.80); add = (0.0, 0.01, 0.05); sat = 0.70; warm = (1.0, 0.80, 0.45)
    for i in range(w*h):
        c = [v/255 for v in rgb[i*3:i*3+3]]
        l = 0.299*c[0] + 0.587*c[1] + 0.114*c[2]
        r = [min(1, max(0, (l + (c[k]-l)*sat)*mul[k] + add[k])) for k in range(3)]
        L_ = lamp[i]
        if L_: r = [r[k] + c[k]*L_*warm[k]*0.95 for k in range(3)]
        s = min(spill[i]*2.5, 1.0)
        if s: r = [r[k] + warm[k]*s*0.35 for k in range(3)]
        if em[i]: r = [1.0, 0.78, 0.38]
        o[i*3:i*3+3] = bytes(int(min(1, v)*255) for v in r)
    RM.write_png(out, w, h, o)

# window metatiles in the shared General tileset (houses, Center, Mart, Gym)
GENERAL_WINDOWS = {0x0b, 0x13, 0x21, 0x41, 0x42, 0x43, 0x58, 0x59, 0x5a, 0x5b, 0x60, 0x61, 0x62, 0x63} | set(range(0x1c0, 0x1ce))
EXCLUDE = {
  'gTileset_Lilycove': set(range(0x22d, 0x230)) | set(range(0x235, 0x238)) | set(range(0x25d, 0x260)) | set(range(0x265, 0x268)),
  'gTileset_Slateport': {0x23c, 0x245, 0x24d, 0x25d, 0x2ff, 0x2fb, 0x303} | set(range(0x308, 0x31d)) | set(range(0x32d, 0x381)),
}
WALL = (189,205,230)
GLASS_KEYS = {(156,180,222), (115,189,246), (98,172,238), (98,164,222)}

# ---- shape-based window finder -------------------------------------------
def glassish(c):
    r, g, b = c
    lum = (0.299*r + 0.587*g + 0.114*b) / 255
    return b >= 150 and b >= r + 12 and lum >= 0.55

SIGN_MIDS = {0x03}

def layer_types(L):
    import render_map as RM
    out = {}
    for key, base in (("primary_tileset", 0), ("secondary_tileset", 0x200)):
        d = PEE + "/" + RM.ts_dir(L[key])
        a = open(d + "/metatile_attributes.bin", "rb").read()
        for i in range(len(a) // 2):
            out[base + i] = (struct.unpack_from("<H", a, i*2)[0] >> 12) & 0xF
    return out

def windows_by_shape(layout_id, png, dbg=None):
    L = layout(layout_id); W, H = L["width"], L["height"]
    LAY = layer_types(L)
    blk = open(PEE + "/" + L["blockdata_filepath"], "rb").read()
    w, h, rgb = load_rgb(png)
    cells = [struct.unpack_from("<H", blk, i*2)[0] for i in range(W*H)]
    def cell(x, y): return cells[(y // 16)*W + x // 16]
    # roof = top two rows of every vertical run of solid cells at least 4 tall
    roof = [False] * (W*H)
    for mx in range(W):
        my = 0
        while my < H:
            if (cells[my*W + mx] >> 10) & 3:
                s0 = my
                while my < H and (cells[my*W + mx] >> 10) & 3: my += 1
                if my - s0 >= 4:
                    roof[s0*W + mx] = roof[(s0+1)*W + mx] = True
            else:
                my += 1
    def col(i): return tuple(rgb[i*3:i*3+3])
    def lum(c): return (0.299*c[0] + 0.587*c[1] + 0.114*c[2]) / 255
    g = bytearray(w*h)
    for y in range(h):
        for x in range(w):
            i = y*w + x; cv = cell(x, y)
            if (cv >> 10) & 3 and (cv & 0x3ff) not in SIGN_MIDS and not roof[(y // 16)*W + x // 16] and glassish(col(i)): g[i] = 1
    seen = bytearray(w*h); em = [0.0]*(w*h); kept = 0
    for s in range(w*h):
        if not g[s] or seen[s]: continue
        comp = [s]; seen[s] = 1; k = 0
        while k < len(comp):
            i = comp[k]; k += 1; x, y = i % w, i // w
            for nx, ny in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
                if 0 <= nx < w and 0 <= ny < h:
                    j = ny*w + nx
                    if g[j] and not seen[j]: seen[j] = 1; comp.append(j)
            if len(comp) > 400: break
        xs = [i % w for i in comp]; ys = [i // w for i in comp]
        bw, bh = max(xs)-min(xs)+1, max(ys)-min(ys)+1; area = len(comp)
        ok = 6 <= area <= 64 and 2 <= bw <= 14 and 2 <= bh <= 14 and not (min(bw, bh) <= 2 and max(bw, bh) >= 5) and area / (bw*bh) >= 0.6
        if ok:
            # framed: every outside 4-neighbour is clearly darker than the glass
            gl = sum(lum(col(i)) for i in comp) / area
            cs = set(comp); border = 0; dark = 0
            for i in comp:
                x, y = i % w, i // w
                for nx, ny in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
                    j = ny*w + nx
                    if 0 <= nx < w and 0 <= ny < h and j not in cs:
                        border += 1
                        if lum(col(j)) < gl - 0.18: dark += 1
            ok = border > 0 and dark / border >= 0.5
        if ok:
            kept += 1
            for i in comp: em[i] = 1.0
    return w, h, rgb, em, cells, W, kept

# ---- curated window metatiles (reviewed visually from work/sheet.png) ------
WINDOW_MT = {
    "gTileset_General": {0x00b, 0x013, 0x021, 0x1c0, 0x1c1, 0x1c2, 0x1c3, 0x1c4},
    "gTileset_Lilycove": {0x20d, 0x20e, 0x20f, 0x225, 0x226, 0x243, 0x244, 0x247, 0x24b, 0x24c, 0x255, 0x272, 0x280, 0x2a5, 0x2ad, 0x2d6, 0x2d7, 0x2ed, 0x2ee, 0x2fb, 0x2fd, 0x306, 0x307, 0x34b, 0x34c, 0x34e, 0x34f},
    "gTileset_Mauville": {0x26f, 0x277, 0x2a3, 0x2a6, 0x2ab},
    "gTileset_Petalburg": {0x217, 0x232, 0x23a, 0x27d, 0x287, 0x28f},
    "gTileset_Dewford": {0x21e, 0x226, 0x233, 0x234, 0x235, 0x236, 0x237},
    "gTileset_EverGrande": {0x201, 0x202, 0x228},
    "gTileset_Fallarbor": {0x29e, 0x2a6},
    "gTileset_Lavaridge": {0x29f},
    "gTileset_Mossdeep": {0x3b8, 0x3b9, 0x3bc, 0x3bd, 0x3c0, 0x3c1, 0x3c4, 0x3c5},
    "gTileset_BattleFrontierOutsideEast": {0x392, 0x394, 0x3fc},
    "gTileset_BattleFrontierOutsideWest": {0x392, 0x394, 0x3fc},
    "gTileset_Rustboro": {0x23a, 0x242, 0x2d0, 0x2d1},
    "gTileset_Slateport": {0x251, 0x253, 0x2d1, 0x2dc},
}

MIN_WINDOW_PX = 10
# small panes confirmed as real windows (Lilycove pillared buildings, top row)
MIN_PX_EXEMPT = {"gTileset_Lilycove": {0x20d, 0x20e, 0x20f, 0x225, 0x226, 0x272, 0x280}}
LAST_SMALL = []

def windows_curated(layout_id, png):
    """Shape detector, then keep only components on whitelisted window metatiles
    and drop tall thin strips (building side edges)."""
    L = layout(layout_id)
    w, h, rgb, em, cells, W, _ = windows_by_shape(layout_id, png)
    def allowed(mt):
        ts = L["primary_tileset"] if mt < 0x200 else L["secondary_tileset"]
        return mt in WINDOW_MT.get(ts, ())
    out = [0.0]*(w*h); seen = bytearray(w*h); kept = 0
    for s in range(w*h):
        if not em[s] or seen[s]: continue
        comp = [s]; seen[s] = 1; k = 0
        while k < len(comp):
            i = comp[k]; k += 1; x, y = i % w, i // w
            for nx, ny in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
                if 0 <= nx < w and 0 <= ny < h:
                    j = ny*w + nx
                    if em[j] and not seen[j]: seen[j] = 1; comp.append(j)
        xs = [i % w for i in comp]; ys = [i // w for i in comp]
        bw, bh = max(xs)-min(xs)+1, max(ys)-min(ys)+1
        if bw <= 3 and bh >= 6: continue
        if not all(allowed(cells[(i // w // 16)*W + (i % w) // 16] & 0x3ff) for i in comp): continue
        kept += 1
        for i in comp: out[i] = 1.0
    for i in door_pixels(layout_id, png): out[i] = 1.0
    for i in tent_pixels(layout_id, png): out[i] = 1.0
    # stray-error rule: a lit region smaller than MIN_WINDOW_PX pixels is not a window
    global LAST_SMALL
    LAST_SMALL = []
    seen = bytearray(w*h)
    for s in range(w*h):
        if not out[s] or seen[s]: continue
        comp = [s]; seen[s] = 1; k = 0
        while k < len(comp):
            i = comp[k]; k += 1; x, y = i % w, i // w
            for nx, ny in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
                if 0 <= nx < w and 0 <= ny < h:
                    j = ny*w + nx
                    if out[j] and not seen[j]: seen[j] = 1; comp.append(j)
        mt = cells[(comp[0] // w // 16)*W + (comp[0] % w) // 16] & 0x3ff
        ts = L["primary_tileset"] if mt < 0x200 else L["secondary_tileset"]
        if len(comp) < MIN_WINDOW_PX and mt not in MIN_PX_EXEMPT.get(ts, ()):
            LAST_SMALL.append(comp)
            for i in comp: out[i] = 0.0
    for i in anchor_pixels(layout_id, png): out[i] = 1.0   # hand-placed, exempt from the rule
    return w, h, rgb, out, cells, W, kept

# ---- glass doors of Poke Marts, Pokemon Centers and Gyms ----------------------
DOOR_MT = {"gTileset_General": {0x41, 0x61, 0x1cd}}   # Mart, PC, Gym door tiles
DOOR_GLASS = (98, 172, 238)
DOOR_GLASS_LOW = (156, 180, 222)   # lower reflection band, door tile only

def door_pixels(layout_id, png):
    """Pixel indices of lit door glass: the door tile (from PC/Mart/Gym warp
    events) and the tile above it, glass colours only."""
    import glob
    L = layout(layout_id); W = L["width"]
    blk = open(PEE + "/" + L["blockdata_filepath"], "rb").read()
    w, h, rgb = load_rgb(png)
    out = set()
    for c in glob.glob(PEE + "/data/maps/*/map.json"):
        d = json.load(open(c))
        if d.get("layout") != layout_id: continue
        for e in d.get("warp_events", []):
            dest = e["dest_map"]
            if not ("POKEMON_CENTER" in dest or dest.endswith("_MART") or "GYM" in dest): continue
            x, y = e["x"], e["y"]
            mt = struct.unpack_from("<H", blk, (y*W + x)*2)[0] & 0x3ff
            ts = L["primary_tileset"] if mt < 0x200 else L["secondary_tileset"]
            if mt not in DOOR_MT.get(ts, ()): continue
            for cy, keys in ((y, (DOOR_GLASS, DOOR_GLASS_LOW)), (y - 1, (DOOR_GLASS,))):
                for py in range(cy*16, cy*16 + 16):
                    for px in range(x*16, x*16 + 16):
                        i = py*w + px
                        if tuple(rgb[i*3:i*3+3]) in keys: out.add(i)
    return out

# ---- Battle Tent dome glass (Verdanturf, Fallarbor, Slateport) ---------------
# Regions are relative to the tent door warp tile (dx, dy): origin = ((dx-2)*16, (dy-5)*16).
# Marked by the user on the phone: top dome band, left/right lower panels, double doors.
TENT_GLASS = ((98, 172, 238), (115, 189, 246))
TENT_REGIONS = (            # (x0, y0, x1, y1) inclusive, in pixels from the origin
    (23, 32, 56, 42),       # top dome band
    (11, 60, 20, 81),       # left lower panel
    (59, 60, 68, 81),       # right lower panel
    (31, 74, 48, 91),       # double doors
)

def tent_pixels(layout_id, png):
    import glob
    L = layout(layout_id)
    w, h, rgb = load_rgb(png)
    out = set()
    for c in glob.glob(PEE + "/data/maps/*/map.json"):
        d = json.load(open(c))
        if d.get("layout") != layout_id: continue
        for e in d.get("warp_events", []):
            if not e["dest_map"].endswith("_BATTLE_TENT_LOBBY"): continue
            ox, oy = (e["x"] - 2)*16, (e["y"] - 5)*16
            for x0, y0, x1, y1 in TENT_REGIONS:
                for py in range(oy + y0, oy + y1 + 1):
                    for px in range(ox + x0, ox + x1 + 1):
                        if 0 <= px < w and 0 <= py < h:
                            i = py*w + px
                            if tuple(rgb[i*3:i*3+3]) in TENT_GLASS: out.add(i)
    return out

# ---- dark glass keyed to a building's anchor metatile -----------------------
# For buildings whose glass shares its colour with outlines, list pixel rects
# relative to an anchor metatile's top-left corner, plus the glass colour(s).
ANCHOR_GLASS = {
    # Mossdeep house: anchor = wall tile left of the door (0x298)
    "gTileset_Mossdeep": {0x298: (
        ((41, 11, 54, 18), ((65, 74, 106),)),   # front window
        ((20, 15, 26, 21), ((65, 74, 106),)),   # diamond pane on the door
    )},
}
# Sootopolis doors (user-marked): two panes above the double door (towers 0x214,
# flat buildings 0x216); six tiny panels in the arched door (0x23f, 0x20c).
_SOOT_DOUBLE = (((2, 14, 6, 15), ((65, 74, 106),)), ((9, 14, 13, 15), ((65, 74, 106),)))
_SOOT_ARCH = tuple(((x0, y, x0 + 2, y), ((98, 106, 98), (82, 90, 82))) for y in (1, 3, 5) for x0 in (3, 10))
# arched doors (0x23f, 0x20c) have no warp: nobody lives there, so they stay dark
ANCHOR_GLASS["gTileset_Sootopolis"] = {0x214: _SOOT_DOUBLE, 0x216: _SOOT_DOUBLE}

def anchor_pixels(layout_id, png):
    L = layout(layout_id); W, H = L["width"], L["height"]
    blk = open(PEE + "/" + L["blockdata_filepath"], "rb").read()
    w, h, rgb = load_rgb(png)
    out = set()
    for i in range(W*H):
        mt = struct.unpack_from("<H", blk, i*2)[0] & 0x3ff
        ts = L["primary_tileset"] if mt < 0x200 else L["secondary_tileset"]
        rects = ANCHOR_GLASS.get(ts, {}).get(mt)
        if not rects: continue
        ox, oy = (i % W)*16, (i // W)*16
        for (x0, y0, x1, y1), cols in rects:
            for py in range(oy + y0, oy + y1 + 1):
                for px in range(ox + x0, ox + x1 + 1):
                    if 0 <= px < w and 0 <= py < h:
                        j = py*w + px
                        if tuple(rgb[j*3:j*3+3]) in cols: out.add(j)
    return out
