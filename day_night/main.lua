-- Day & Night for Pokemon Emerald, Ruby and Sapphire.
--
-- Colour grade for morning, day, evening and night on outdoor maps, drawn
-- right after the engine's weather pass (field_weather.draw), so text boxes
-- and menus keep their normal colours. The period follows the game's own clock
-- (Rtc.calcLocalTime) with the Gen 5/6 hours from pokeemerald-expansion:
-- morning 4-11, day 11-18, evening 18-21, night 21-4.
--
-- Stepped transitions: over the last hour of each period the grade moves
-- toward the next one in four 15-minute steps (20/40/60/80%), then lands on
-- it at the hour. Changing TIME OF DAY in the menu steps to the new look in
-- four quick steps instead of snapping.
--
-- Lights: per-map light data, zlib-compressed RGBA8 (lights/EM_<MAP>.rgba.z for
-- Emerald, lights/RS_<MAP>.rgba.z shared by Ruby and Sapphire, whose town maps
-- are identical), baked by tools/bake_all.py, one texel per map pixel:
--   R = street-lamp light, G = lamp tile (globe may glow),
--   B = 255 lit window/door pixel, else window spill.
-- Lights are off in the morning and day and on in the evening and at
-- night. The light map is drawn at (-camX, -camY), the same placement the
-- engine uses for tiles (field_view.lua), so it lines up at any screen size.
local SHADER = [[
extern vec3 mul;
extern vec3 add;
extern float sat;
extern float light;
extern float haslights;
extern Image lightmap;

const vec3 GLOBE = vec3(156.0, 181.0, 222.0) / 255.0;
const vec3 GLOBE_HI = vec3(222.0, 230.0, 239.0) / 255.0;
const vec3 WARM = vec3(1.0, 0.80, 0.45);
const vec3 LAMP_COL = vec3(1.0, 0.66, 0.30);
const float LAMP_STR = 0.75;
const vec3 GLOBE_COL = vec3(1.0, 0.80, 0.45);

bool near(vec3 a, vec3 b) { vec3 d = abs(a - b); return max(d.r, max(d.g, d.b)) < 0.022; }

vec4 effect(vec4 color, Image tex, vec2 tc, vec2 sc)
{
  vec4 c = Texel(tex, tc);
  float l = dot(c.rgb, vec3(0.299, 0.587, 0.114));
  vec3 r = clamp(mix(vec3(l), c.rgb, sat) * mul + add, 0.0, 1.0);
  if (haslights < 0.5 || light <= 0.0) return vec4(r, c.a);

  vec4 m = Texel(lightmap, tc);
  bool win = m.b > 0.998;
  float spill = win ? 0.0 : m.b * 255.0 / 254.0;
  r += WARM * spill * 0.35 * light;
  float a = m.r * LAMP_STR * light;
  r = r * (1.0 - a) + c.rgb * LAMP_COL * a;
  if (m.g > 0.5 && m.r > 0.55 && (near(c.rgb, GLOBE) || near(c.rgb, GLOBE_HI))) r = mix(r, GLOBE_COL, light);
  if (win) {
    float k = (l - 0.75) / 0.15;
    vec3 w = vec3(1.0, min(1.0, 0.78 + 0.17 * max(0.0, k)), 0.38 + 0.37 * clamp(k, 0.0, 1.0));
    r = mix(r, w, light);
  }
  return vec4(clamp(r, 0.0, 1.0), c.a);
}
]]

-- grades: colour multiply, colour add, saturation, light strength
local GRADES = {
  morning = { mul = { 1.00, 0.88, 0.84 }, add = { 0.05, 0.03, 0.06 }, sat = 0.90, light = 0.0 },
  day     = { mul = { 1.00, 1.00, 1.00 }, add = { 0.00, 0.00, 0.00 }, sat = 1.00, light = 0.0 },
  evening = { mul = { 1.05, 0.80, 0.62 }, add = { 0.04, 0.00, 0.03 }, sat = 1.00, light = 1.0 },
  night   = { mul = { 0.42, 0.50, 0.80 }, add = { 0.00, 0.01, 0.05 }, sat = 0.70, light = 1.0 },
}
-- period start hours, in order through the day
local PERIODS = { { "morning", 4 }, { "day", 11 }, { "evening", 18 }, { "night", 21 } }
local STEP_MIN, STEPS = 15, 4          -- clock transition: 4 steps of 15 minutes
local ANIM_STEPS, ANIM_STEP_S = 4, 0.25 -- menu change: 4 steps, 0.25 s apart

local function lerp(a, b, t) return a + (b - a) * t end
local function mix(g1, g2, t)
  if t <= 0 then return g1 end
  if t >= 1 then return g2 end
  return {
    mul = { lerp(g1.mul[1], g2.mul[1], t), lerp(g1.mul[2], g2.mul[2], t), lerp(g1.mul[3], g2.mul[3], t) },
    add = { lerp(g1.add[1], g2.add[1], t), lerp(g1.add[2], g2.add[2], t), lerp(g1.add[3], g2.add[3], t) },
    sat = lerp(g1.sat, g2.sat, t), light = lerp(g1.light, g2.light, t),
  }
end
local function same(a, b)
  if a == b then return true end
  for i = 1, 3 do
    if math.abs(a.mul[i] - b.mul[i]) > 1e-4 or math.abs(a.add[i] - b.add[i]) > 1e-4 then return false end
  end
  return math.abs(a.sat - b.sat) < 1e-4 and math.abs(a.light - b.light) < 1e-4
end

-- grade for a clock time: current period, stepping toward the next one over
-- the last hour (20/40/60/80%), landing on it at the hour
local function gradeAt(hours, minutes)
  local m = (hours % 24) * 60 + minutes
  local cur, nxt, nextStart = nil, nil, nil
  for i = #PERIODS, 1, -1 do
    local s = PERIODS[i][2] * 60
    if m >= s then cur = i; break end
  end
  cur = cur or #PERIODS  -- before 4:00 is still night
  local n = cur % #PERIODS + 1
  nextStart = PERIODS[n][2] * 60
  local left = (nextStart - m) % 1440       -- minutes until the next period
  local g = GRADES[PERIODS[cur][1]]
  local window = STEP_MIN * STEPS
  if left > 0 and left <= window then
    local step = math.floor((window - left) / STEP_MIN) + 1   -- 1..4
    return mix(g, GRADES[PERIODS[n][1]], step / (STEPS + 1)), PERIODS[cur][1]
  end
  return g, PERIODS[cur][1]
end

return function(mod)
  local GAMES = { emerald = true, ruby = true, sapphire = true }
  if not GAMES[require("src.core.GameVersion").get()] then return end

  mod.options:define({
    { key = "time", label = "TIME OF DAY", type = "choice", default = "auto",
      choices = { { "CLOCK", "auto" }, { "MORNING", "morning" }, { "DAY", "day" },
                  { "EVENING", "evening" }, { "NIGHT", "night" } },
      help = "CLOCK follows the game's clock. The others lock one time of day." },
  })

  local G = love.graphics
  local FW = require("src.core.game3.field_weather")
  local Dataset = require("src.core.game3.dataset")
  local origDraw = FW.draw
  local shader, tmp, lightCv
  local sizes, cache = nil, {}
  local lastChoice, anim = nil, nil   -- anim = { from, to, t0 }
  local shown = GRADES.day

  local function session()
    local Runtime = require("src.core.game3.runtime")
    return Runtime.getSession and Runtime.getSession(), Runtime
  end

  -- current map header (map.lua Map.currentDef; Dataset.map as fallback)
  local function outdoors(s)
    local okM, Map = pcall(require, "src.core.game3.map")   -- package.loaded is not visible to mods
    local def = okM and Map and Map.currentDef and Map.currentDef()
    if not def and s and s.map and Dataset.map then def = Dataset.map(s.map) end
    return def ~= nil and Dataset.isOutdoorMapType(def.mapType)
  end

  local function choice()
    local ok, v = pcall(function() return mod.options:get("time") end)
    v = ok and v or "auto"
    if v ~= "auto" and not GRADES[v] then v = "auto" end
    return v
  end

  local function clockGrade(s)
    local ok, lt = pcall(function()
      return require("src.core.game3.rtc").calcLocalTime(s)
    end)
    if not ok or type(lt) ~= "table" then return GRADES.day end
    return (gradeAt(tonumber(lt.hours) or 12, tonumber(lt.minutes) or 0))
  end

  -- light-file name for a map id: Ruby (RU_) and Sapphire (SA_) share RS_ files
  local function lightName(map)
    return (map:gsub("^RU_", "RS_"):gsub("^SA_", "RS_"))
  end

  local function readLights(name, size)
    local data = mod:read("lights/" .. name .. ".rgba.z")
    if data then
      local ok, raw = pcall(love.data.decompress, "string", "zlib", data)
      data = ok and raw or nil
    else
      data = mod:read("lights/" .. name .. ".rgba")
    end
    return (data and #data == size) and data or nil
  end

  local function lightsFor(map)
    if cache[map] ~= nil then return cache[map] or nil end
    if not sizes then
      sizes = {}
      local idx = mod:read("lights/index.txt") or ""
      for name, w, h in idx:gmatch("(%S+)%s+(%d+)%s+(%d+)") do sizes[name] = { tonumber(w), tonumber(h) } end
    end
    local name = lightName(map)
    local sz = sizes[name]
    local img = false
    if sz then
      local data = readLights(name, sz[1] * sz[2] * 4)
      if data then
        img = G.newImage(love.image.newImageData(sz[1], sz[2], "rgba8", data))
        img:setFilter("nearest", "nearest")
      end
    end
    cache[map] = img
    return img or nil
  end

  -- the grade to draw this frame (handles the stepped menu-change animation)
  local function currentGrade(s)
    local c = choice()
    local target = (c == "auto") and clockGrade(s) or GRADES[c]
    local now = love.timer.getTime()
    if lastChoice ~= nil and c ~= lastChoice then
      anim = { from = shown, to = target, t0 = now }
    end
    lastChoice = c
    if anim then
      local step = math.floor((now - anim.t0) / ANIM_STEP_S) + 1
      if step >= ANIM_STEPS then
        anim = nil
      else
        anim.to = target
        shown = mix(anim.from, anim.to, step / ANIM_STEPS)
        return shown
      end
    end
    shown = target
    return shown
  end

  local function pass(camX, camY)
    local s = session()
    if not s then return end
    local g = currentGrade(s)
    if not outdoors(s) or same(g, GRADES.day) then return end
    local cur = G.getCanvas()
    if not cur then return end
    local w, h = cur:getWidth(), cur:getHeight()
    shader = shader or G.newShader(SHADER)
    if not tmp or tmp:getWidth() ~= w or tmp:getHeight() ~= h then
      tmp = G.newCanvas(w, h, { dpiscale = 1 }); tmp:setFilter("nearest", "nearest")
      lightCv = G.newCanvas(w, h, { dpiscale = 1 }); lightCv:setFilter("nearest", "nearest")
    end
    local img = (g.light > 0) and s.map and lightsFor(s.map) or nil
    G.push("all")
    G.origin(); G.setScissor(); G.setShader()
    if img then
      G.setCanvas(lightCv); G.clear(0, 0, 0, 1)
      G.setBlendMode("replace", "premultiplied"); G.setColor(1, 1, 1, 1)
      G.draw(img, -math.floor(camX or 0), -math.floor(camY or 0))
    end
    G.setCanvas(tmp)
    G.setBlendMode("replace", "premultiplied"); G.setColor(1, 1, 1, 1)
    G.draw(cur, 0, 0)
    G.setCanvas(cur)
    G.setShader(shader)
    shader:send("mul", g.mul); shader:send("add", g.add); shader:send("sat", g.sat)
    shader:send("light", g.light); shader:send("haslights", img and 1 or 0)
    shader:send("lightmap", lightCv)
    G.draw(tmp, 0, 0)
    G.pop()
  end

  FW.draw = function(camX, camY, canvasW, canvasH, ...)
    local r1, r2 = origDraw(camX, camY, canvasW, canvasH, ...)
    pcall(pass, camX, camY)
    return r1, r2
  end
end
