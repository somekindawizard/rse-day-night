# Bake Day & Night light maps for Emerald (EM_) and Ruby/Sapphire (RS_, shared:
# the two games' town maps are identical). Writes zlib-compressed RGBA8,
# one texel per map pixel, plus index.txt:
#   R = street-lamp light 0..255      G = 255 inside a lamp tile (globe may glow)
#   B = 255 lit window pixel, else window spill 0..254      A = 255
# usage: bake_all.py OUT_DIR [--raw]
import sys, os, math, zlib
sys.path.insert(0, os.path.dirname(__file__))
import render_map as RM, lights as LT, rs_lights as RSL

LAMPS = {"gTileset_Rustboro": {0x212, 0x213}}
EM_TOWNS = ["LITTLEROOT_TOWN", "OLDALE_TOWN", "PETALBURG_CITY", "RUSTBORO_CITY", "DEWFORD_TOWN",
            "SLATEPORT_CITY", "MAUVILLE_CITY", "VERDANTURF_TOWN", "FALLARBOR_TOWN", "LAVARIDGE_TOWN",
            "FORTREE_CITY", "LILYCOVE_CITY", "MOSSDEEP_CITY", "SOOTOPOLIS_CITY", "PACIFIDLOG_TOWN",
            "EVER_GRANDE_CITY", "BATTLE_FRONTIER_OUTSIDE_WEST", "BATTLE_FRONTIER_OUTSIDE_EAST"]
RS_TOWNS = EM_TOWNS[:16]

def encode(t, w, h, em, cells, W):
    L = LT.layout("LAYOUT_" + t)
    spill = LT.box_blur(LT.box_blur(em, w, h, 3), w, h, 3)
    lamp = [0.0]*(w*h); cellmask = bytearray(w*h); mids = LAMPS.get(L["secondary_tileset"], set()); nl = 0
    for i, c in enumerate(cells):
        if (c & 0x3ff) in mids:
            nl += 1; tx, ty = (i % W)*16, (i // W)*16
            for y in range(ty, ty+16):
                for x in range(tx, tx+16): cellmask[y*w+x] = 255
            cx, cy = tx + 7, ty + 3
            for y in range(max(0, cy-34), min(h, cy+35)):
                for x in range(max(0, cx-34), min(w, cx+35)):
                    d = math.hypot(x-cx, y-cy)/34
                    if d < 1: lamp[y*w+x] += (1-d)**2
    o = bytearray(w*h*4)
    for i in range(w*h):
        b = 255 if em[i] else int(min(spill[i]*2.5, 1.0)*254)
        o[i*4:i*4+4] = bytes((int(min(lamp[i], 1.0)*255), cellmask[i], b, 255))
    return bytes(o), nl

def main():
    out = sys.argv[1]; raw = "--raw" in sys.argv
    os.makedirs(out, exist_ok=True); index = []
    def emit(name, t, w, h, em, cells, W):
        data, nl = encode(t, w, h, em, cells, W)
        if raw: open(os.path.join(out, name + ".rgba"), "wb").write(data)
        else: open(os.path.join(out, name + ".rgba.z"), "wb").write(zlib.compress(data, 9))
        index.append("%s %d %d" % (name, w, h)); print(name, w, h, "lit", int(sum(em)), "lamps", nl, flush=True)
    for t in EM_TOWNS:
        w, h, rgb, em, cells, W = RSL._curated(RSL.EM_ROOT, RSL.EM_MAPS, t)
        emit("EM_" + t, t, w, h, em, cells, W)
    for t in RS_TOWNS:
        w, h, rgb, em, cells, W, _ = RSL.rs_windows(t)
        RSL._use(RSL.RS_ROOT)
        emit("RS_" + t, t, w, h, em, cells, W)
    open(os.path.join(out, "index.txt"), "w").write("\n".join(index) + "\n")

if __name__ == "__main__":
    main()
