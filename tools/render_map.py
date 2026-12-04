# Render a pokeemerald-expansion map layout to PNG (bottom+top layers), exact palette colours.
import json, struct, zlib, sys, os, re
PEE = os.environ.get("PEE_ROOT", "pokeemerald-expansion")   # pret tree to read (switched at run time)

def read_png_indexed(p):
    b = open(p, "rb").read(); i = 8; idat = b""; plte = None
    while i < len(b):
        n, t = struct.unpack(">I4s", b[i:i+8]); d = b[i+8:i+8+n]; i += 12 + n
        if t == b"IHDR": w, h, depth, ctype = struct.unpack(">IIBB", d[:10])
        elif t == b"IDAT": idat += d
        elif t == b"PLTE": plte = d
    raw = zlib.decompress(idat); bpp = 1; stride = (w * depth + 7) // 8
    rows = []; prev = bytearray(stride); k = 0
    for y in range(h):
        f = raw[k]; line = bytearray(raw[k+1:k+1+stride]); k += 1 + stride
        for x in range(stride):
            a = line[x-bpp] if x >= bpp else 0; c = prev[x-bpp] if x >= bpp else 0; up = prev[x]
            if f == 1: line[x] = (line[x] + a) & 255
            elif f == 2: line[x] = (line[x] + up) & 255
            elif f == 3: line[x] = (line[x] + (a + up) // 2) & 255
            elif f == 4:
                pp = a + up - c; pa, pb, pc = abs(pp-a), abs(pp-up), abs(pp-c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else up if pb <= pc else c)) & 255
        prev = line
        px = []
        for x in range(w):
            if depth == 4: v = line[x//2]; px.append((v >> 4) if x % 2 == 0 else (v & 15))
            elif depth == 8: px.append(line[x])
        rows.append(px)
    return w, h, rows

def write_png(p, w, h, rgb):
    raw = b"".join(b"\x00" + bytes(rgb[y*w*3:(y+1)*w*3]) for y in range(h))
    def chunk(t, d): return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    open(p, "wb").write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))

def pal(p):
    L = open(p).read().split(); n = int(L[2]); return [tuple(map(int, L[3+i*3:6+i*3])) for i in range(n)]

def ts_dir(sym):
    name = re.sub(r"(?<!^)(?=[A-Z])", "_", sym.replace("gTileset_", "")).lower()
    for kind in ("primary", "secondary"):
        if os.path.isdir("%s/data/tilesets/%s/%s" % (PEE, kind, name)):
            return "data/tilesets/%s/%s" % (kind, name)
    return ts_dir_old(sym)

def ts_dir_old(sym):
    # gTileset_General -> primary/general ; gTileset_Rustboro -> secondary/rustboro
    src = open(PEE + "/src/data/tilesets/headers.h").read()
    m = re.search(r"const struct Tileset %s\s*=\s*\{(.*?)\};" % sym, src, re.S)
    tiles = re.search(r"\.tiles\s*=\s*(\w+)", m.group(1)).group(1)
    g = open(PEE + "/src/data/tilesets/graphics.h").read()
    path = re.search(r"%s\[\]\s*=\s*INCGFX_U32\(\"(.*?)\"" % tiles, g) or re.search(r"%s\[\]\s*=\s*INCBIN_U32\(\"(.*?)\"" % tiles, g)
    return os.path.dirname(path.group(1))

def load_ts(sym):
    d = PEE + "/" + ts_dir(sym)
    w, h, rows = read_png_indexed(d + "/tiles.png")
    tiles = []
    for ty in range(h // 8):
        for tx in range(w // 8):
            tiles.append([rows[ty*8+y][tx*8:tx*8+8] for y in range(8)])
    pals = [pal(d + "/palettes/%02d.pal" % i) for i in range(16)]
    mt = open(d + "/metatiles.bin", "rb").read()
    metas = [struct.unpack_from("<8H", mt, i*16) for i in range(len(mt) // 16)]
    return tiles, pals, metas

def render(layout_id, out):
    L = [l for l in json.load(open(PEE + "/data/layouts/layouts.json"))["layouts"] if l.get("id") == layout_id][0]
    pt, pp, pm = load_ts(L["primary_tileset"]); st, sp, sm = load_ts(L["secondary_tileset"])
    NP = 512  # primary tiles / metatiles in Emerald
    pals = pp[:6] + sp[6:]
    W, H = L["width"], L["height"]; b = open(PEE + "/" + L["blockdata_filepath"], "rb").read()
    rgb = bytearray(W*16*H*16*3)
    for my in range(H):
        for mx in range(W):
            mid = struct.unpack_from("<H", b, (my*W+mx)*2)[0] & 0x3ff
            meta = pm[mid] if mid < NP else sm[mid - NP]
            for layer in (0, 1):
                for q in range(4):
                    e = meta[layer*4 + q]; ti = e & 0x3ff; hf = e >> 10 & 1; vf = e >> 11 & 1; pi = e >> 12
                    tile = pt[ti] if ti < NP else (st[ti - NP] if ti - NP < len(st) else None)
                    if tile is None: continue
                    for y in range(8):
                        for x in range(8):
                            c = tile[7-y if vf else y][7-x if hf else x]
                            if c == 0 and layer == 1: continue
                            if c == 0 and layer == 0: c = 0
                            col = pals[pi][c]
                            X = mx*16 + (q % 2)*8 + x; Y = my*16 + (q // 2)*8 + y
                            o = (Y*W*16 + X)*3; rgb[o:o+3] = bytes(col)
    write_png(out, W*16, H*16, rgb)
    return W, H

if __name__ == "__main__":
    print(render(sys.argv[1], sys.argv[2]))
