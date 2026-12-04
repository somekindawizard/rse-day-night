# Ruby/Sapphire light masks, carried over from the reviewed Emerald masks.
#
# R/S town layouts use the same metatile numbers in (nearly) the same cells as
# Emerald, but R/S re-coloured or re-drew much of the glass, so Emerald's colour
# rules light only part of each pane (or none, as in Rustboro). For every cell
# whose metatile number matches Emerald's, the Emerald-lit pixel positions are
# carried over, keeping only R/S pixels whose colour lies mostly inside the lit
# area of that metatile (the pane), not on its frame. The R/S result of the
# normal Emerald rules is added on top.
import os, sys, struct, collections
sys.path.insert(0, os.path.dirname(__file__))
import render_map as RM, lights as LT

EM_ROOT = os.environ.get("PEE_ROOT", "pokeemerald-expansion")   # rh-hideout/pokeemerald-expansion checkout
RS_ROOT = os.environ.get("RUBY_ROOT", "pokeruby")                 # pret/pokeruby checkout
D = os.environ.get("BUILD_DIR", "build")                          # rendered town maps are cached here
EM_MAPS, RS_MAPS = os.path.join(D, "maps", ""), os.path.join(D, "maps_rs", "")

def _use(root):
    RM.PEE = root; LT.PEE = root

def _curated(root, maps, t):
    _use(root)
    png = maps + t.lower() + ".png"
    if not os.path.exists(png):
        os.makedirs(maps, exist_ok=True); RM.render("LAYOUT_" + t, png)
    w, h, rgb, out, cells, W, kept = LT.windows_curated("LAYOUT_" + t, png)
    return w, h, rgb, out, cells, W

# R/S-only panes the carry-over can't map (solid dark panes where Emerald has a
# 4-pane grid): pixel rects inside the metatile, with the pane colours.
_D, _G, _M, _B, _Y = (98, 98, 123), (131, 131, 139), (139, 148, 156), (156, 180, 213), (156, 156, 123)
_N = (65, 74, 106)                              # navy pane (also the outline colour: rects keep it to the pane)
_SC = ((148, 164, 238), (180, 213, 255))        # Space Center window glass
RS_GLASS = {
    "gTileset_Rustboro": {
        0x242: (((4, 2, 11, 12), (_D, _G, _M, _B)),),     # tall house/apartment window
        0x23a: (((3, 4, 12, 11), (_D, _G, _Y)),),         # wide house window
    },
    # Mossdeep houses: navy panes spanning 0x29a | 0x354 | 0x29b (row below: 0x2a2 | 0x35c | 0x2a3)
    "gTileset_Mossdeep": {
        0x29a: (((9, 11, 15, 15), (_N,)),), 0x2a2: (((9, 0, 15, 2), (_N,)),),
        0x29b: (((0, 11, 7, 15), (_N,)),),  0x2a3: (((0, 0, 7, 2), (_N,)),),
        0x354: (((0, 11, 6, 15), (_N,)), ((10, 11, 15, 15), (_N,))),
        0x35c: (((0, 0, 6, 2), (_N,)), ((10, 0, 15, 2), (_N,))),
        # Space Center window strips (not the glass annex 0x2dd)
        **{m: (((0, 3, 15, 5), _SC),) for m in (0x2c7, 0x2cf, 0x2da, 0x2db, 0x2dc, 0x2de, 0x2df, 0x2e2, 0x2e3, 0x2e4, 0x2e6, 0x2e7)},
    },
}
# Contest Hall glass door (door 0x1db, 0x1d3 above): lit in the towns where
# Emerald has a lit Battle Tent instead. Lilycove's hall stays dark, as in Emerald.
CONTEST_TOWNS = {"SLATEPORT_CITY", "VERDANTURF_TOWN", "FALLARBOR_TOWN"}
CONTEST_DOOR = {0x1d3, 0x1db}
CONTEST_GLASS = ((115, 189, 246), (98, 172, 238))

def _contest_doors(t, w, h, rgb, cells, W):
    if t not in CONTEST_TOWNS: return set()
    out = set()
    for ci in range(len(cells)):
        if cells[ci] & 0x3ff not in CONTEST_DOOR: continue
        ox, oy = (ci % W)*16, (ci // W)*16
        for y in range(oy, oy + 16):
            for x in range(ox, ox + 16):
                i = y*w + x
                if tuple(rgb[i*3:i*3+3]) in CONTEST_GLASS: out.add(i)
    return out

def _rs_glass(t, w, h, rgb, cells, W):
    L = LT.layout("LAYOUT_" + t); out = set()
    for ci in range(len(cells)):
        mt = cells[ci] & 0x3ff
        ts = L["primary_tileset"] if mt < 0x200 else L["secondary_tileset"]
        for (x0, y0, x1, y1), cols in RS_GLASS.get(ts, {}).get(mt, ()):
            ox, oy = (ci % W)*16, (ci // W)*16
            for y in range(oy + y0, oy + y1 + 1):
                for x in range(ox + x0, ox + x1 + 1):
                    i = y*w + x
                    if tuple(rgb[i*3:i*3+3]) in cols: out.add(i)
    return out

def rs_windows(t, share=0.1, min_lum=0.45, edge_in=0.3):
    ew, eh, ergb, eout, ecells, eW = _curated(EM_ROOT, EM_MAPS, t)
    w, h, rgb, out, cells, W = _curated(RS_ROOT, RS_MAPS, t)
    _use(RS_ROOT)
    out = list(out)
    if (ew, eh) != (w, h): return w, h, rgb, out, cells, W, {}
    # per metatile id: Emerald-lit offsets inside the 16x16 cell, and R/S colours
    lit_off = collections.defaultdict(set); cell_list = collections.defaultdict(list)
    for ci in range(W*(h // 16)):
        mt = cells[ci] & 0x3ff
        if ecells[ci] & 0x3ff != mt: continue
        ox, oy = (ci % W)*16, (ci // W)*16
        offs = {(x, y) for y in range(16) for x in range(16) if eout[(oy+y)*w + ox+x]}
        if offs:
            lit_off[mt] |= offs; cell_list[mt].append(ci)
    report = {}
    def lum(c): return (0.299*c[0] + 0.587*c[1] + 0.114*c[2]) / 255
    for mt, offs in lit_off.items():
        inside_c = collections.Counter(); all_c = collections.Counter(); edge = set()
        for ci in cell_list[mt]:
            ox, oy = (ci % W)*16, (ci // W)*16
            for y in range(16):
                for x in range(16):
                    i = (oy+y)*w + ox+x; c = tuple(rgb[i*3:i*3+3])
                    all_c[c] += 1
                    if x in (0, 15) or y in (0, 15): edge.add(c)
                    if (x, y) in offs: inside_c[c] += 1
        tot = sum(inside_c.values())
        # pane colours: common inside the carried area, light, and either off the cell
        # edge or mostly inside the carried area (panes that straddle two cells)
        glass = {c for c, n in inside_c.items() if n >= share*tot and lum(c) >= min_lum
                 and (c not in edge or n >= edge_in*all_c[c])}
        report[mt] = glass
        for ci in cell_list[mt]:
            ox, oy = (ci % W)*16, (ci // W)*16
            def g(x, y): i = (oy+y)*w + ox+x; return tuple(rgb[i*3:i*3+3]) in glass
            stack = [(x, y) for (x, y) in offs if g(x, y)]; seen = set(stack)
            while stack:   # fill the pane out to its frame, inside this cell
                x, y = stack.pop(); out[(oy+y)*w + ox+x] = 1.0
                for nx, ny in ((x+1, y), (x-1, y), (x, y+1), (x, y-1)):
                    if 0 <= nx < 16 and 0 <= ny < 16 and (nx, ny) not in seen and g(nx, ny):
                        seen.add((nx, ny)); stack.append((nx, ny))
    for i in _rs_glass(t, w, h, rgb, cells, W): out[i] = 1.0
    for i in _contest_doors(t, w, h, rgb, cells, W): out[i] = 1.0
    return w, h, rgb, out, cells, W, report
