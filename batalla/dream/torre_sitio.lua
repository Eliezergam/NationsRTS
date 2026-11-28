--- La torre del asentamiento en la escena 3D del sitio (Valeria): el
-- rascacielos de Camila (tools/blender/torre_3d.py, contrato en
-- docs/torre-asentamiento.md) con el pie en la plaza del centro del plano
-- (Plano:asentamiento, `plano.torre`) y la corona del color de la nación.
--
-- Lo que hace en el juego:
--   * Dos niveles de detalle: torre.glb de cerca y torre_lejos.glb desde
--     `TorreSitio.distanciaLejos` m, con un fundido corto por tramado
--     (batalla/dream/nivel_detalle.lua) para que el cambio no salte.
--   * Cristal: los materiales `torreVidrio` (fachada) y `torreVidrioInterior`
--     (vitrinas) con transparencia y el reflejo del cielo del sombreador
--     `cristalBatalla` (batalla/dream/cristal.lua), el de los cristales del
--     camión.
--   * Puertas: `puertaIzq` y `puertaDer` se corren lo que diga la torre del
--     mundo (batalla/sitios/torre.lua), que también mueve su colisión.
--   * Luces de torre.lua (techo, focos de fachada, pantallas y balizas): las
--     `TorreSitio.lucesCerca` más cercanas a la cámara, siempre las mismas en
--     número (el sombreador no se recompila); los focos solo de noche. Las
--     balizas de la antena parpadean con su ritmo y se ven como un punto de
--     luz de tamaño mínimo en pantalla.
--   * Las piezas `giro*` (el radar) giran sobre su eje.
--
--   local torre = TorreSitio.nueva(dream, conversor, plano, color, torreMundo)
--   torre:dibujar(ojoX, ojoY, ojoZ)   -- ojo en px del juego

local NivelDetalle = require('batalla.dream.nivel_detalle')
local BibliotecaPbr = require('batalla.dream.biblioteca_pbr')
local Conversor = require('batalla.dream.conversor')
local Malla = require('batalla.malla')
local Tono = require('batalla.dream.tono')
local TorreAsentamiento = require('batalla.sitios.torre')

local TorreSitio = {}
TorreSitio.__index = TorreSitio

TorreSitio.carpeta = 'assets/batalla/torre/'
TorreSitio.modelo = TorreSitio.carpeta .. 'torre'
TorreSitio.modeloLejos = TorreSitio.carpeta .. 'torre_lejos'
TorreSitio.materiales = TorreSitio.carpeta .. 'materiales'

-- Cambio de nivel (m del ojo a la torre) con su margen para no parpadear.
TorreSitio.distanciaLejos = 150
TorreSitio.margen = 12

-- Vidrio de la fachada: lo que tiñe (alfa) y su color, un gris verdoso de
-- muro cortina; el reflejo del cielo lo pone el sombreador. El de dentro
-- (vitrinas, mamparas), casi claro.
TorreSitio.vidrioFachada = { 0.42, 0.52, 0.54, 0.38, rugosidad = 0.04 }
TorreSitio.vidrioInterior = { 0.9, 0.97, 0.96, 0.12, rugosidad = 0.03 }

-- Luces: cuántas se encienden a la vez (las más cercanas a la cámara) y
-- hasta qué distancia de la torre (m) se encienden.
TorreSitio.lucesCerca = 8
TorreSitio.alcanceLuces = 400
-- Luz de cada tipo donde alumbra (unidades de la luz de 3Dream, como las
-- campanas del almacén en su suelo) y a qué distancia (m): el brillo de la
-- lámpara sale de ahí y de su caída.
TorreSitio.brillo = {
    techo = { 4.5, 3 },
    foco = { 3, 25 },
    pantalla = { 0.5, 1 },
    baliza = { 1.5, 3 },
}
-- Peso de cada tipo al elegir las luces que se encienden (las más cercanas,
-- con la distancia partida por esto): de noche, los focos de la fachada se
-- ven desde más lejos que una lámpara del techo.
TorreSitio.peso = {
    techo = 1,
    foco = 4,
    pantalla = 0.5,
    baliza = 2,
}
TorreSitio.cono = {
    techo = { 70, 45 },
    foco = { 40, 22 },
}
-- Balizas: radio real (m) y mínimo en pantalla (px), y la parte de cada
-- periodo que están encendidas. `ritmo` en torre.lua: destellos por segundo.
TorreSitio.radioBaliza = 0.25
TorreSitio.pixelesBaliza = 3
TorreSitio.encendidaBaliza = 0.35

local dream
local mat4

--- Todas las mallas de `objeto` (y de sus hijos) con su transformación
-- desde la raíz del modelo y el nombre del objeto que las lleva.
local function recorrer(objeto, padre, salida)
    for nombre, hijo in pairs(objeto.objects or {}) do
        local t = hijo.transform and (padre * hijo.transform) or padre
        for _, malla in ipairs(hijo.meshes or {}) do
            salida[#salida + 1] = { malla = malla, base = t, objeto = nombre }
        end
        recorrer(hijo, t, salida)
    end
    return salida
end

--- Material de vidrio con el sombreador de los cristales.
local function materialVidrio(nombre, v, original)
    local material = original and original:clone() or dream:newMaterial(nombre)
    material.name = nombre
    material:setColor(v[1], v[2], v[3], v[4])
    material:setRoughness(v.rugosidad)
    material:setMetallic(0)
    material:setIOR(1.0)
    material:setAlpha()
    if not dream.shaderRegister.cristalBatalla then
        dream:registerShader('batalla/dream/cristal', 'cristalBatalla')
    end
    material:setWorldShader('cristalBatalla')
    -- El vidrio no tapa el sol (sus sombras las dan los marcos).
    material:throwsShadow(false)
    return material
end

--- Un nivel del modelo (`ruta` sin extensión): sus piezas con el material
-- que toca a cada una. nil si falta el .glb.
function TorreSitio:cargarNivel(ruta, color)
    if not love.filesystem.getInfo(ruta .. '.glb', 'file') then
        return nil
    end
    local objeto = dream:loadObject(ruta, { decodeBlenderNames = false })
    local nivel = { objeto = objeto, piezas = recorrer(objeto, mat4.getIdentity(), {}), vidrios = 0 }
    for _, p in ipairs(nivel.piezas) do
        local material = p.malla:getMaterial()
        local nombre = material and material.name or ''
        if nombre == 'torreVidrio' then
            self.vidrio = self.vidrio or materialVidrio('torreVidrioVivo', TorreSitio.vidrioFachada, material)
            p.malla:setMaterial(self.vidrio)
            nivel.vidrios = nivel.vidrios + 1
        elseif nombre == 'torreVidrioInterior' then
            self.vidrioDentro = self.vidrioDentro or materialVidrio('torreVidrioInteriorVivo', TorreSitio.vidrioInterior, material)
            p.malla:setMaterial(self.vidrioDentro)
            nivel.vidrios = nivel.vidrios + 1
        elseif nombre == 'torreCorona' and color then
            -- Una copia: el material del .glb lo comparten todas las torres.
            self.corona = self.corona or material:clone()
            self.corona:setColor(color[1], color[2], color[3], 1)
            p.malla:setMaterial(self.corona)
        end
        p.puerta = self.puertasDe[p.objeto]
        p.giro = self.girosDe[p.objeto]
        p.transformacion = self.raiz * p.base
    end
    -- Copias tramadas de las piezas opacas para el fundido entre niveles.
    nivel.tramadas = {}
    for paso, alfa in ipairs(NivelDetalle.pasos) do
        local lista = {}
        for _, p in ipairs(nivel.piezas) do
            local material = p.malla:getMaterial()
            if material and not material.alpha then
                local copia = p.malla:instance()
                local m = material:clone()
                local c = m.color or { 1, 1, 1, 1 }
                m:setColor(c[1], c[2], c[3], alfa)
                m:setDither()
                copia.material = m
                lista[#lista + 1] = { malla = copia, pieza = p }
            end
        end
        nivel.tramadas[paso] = lista
    end
    return nivel
end

--- La torre del `plano` (nil si el plano no tiene plaza de torre o falta el
-- modelo). `color`: el de la nación dueña, para la corona. `mundo`: la torre
-- del mundo (batalla/sitios/torre.lua), con sus datos y sus puertas.
function TorreSitio.nueva(motor, conversor, plano, color, mundo)
    if not (plano and plano.torre) or not love.filesystem.getInfo(TorreSitio.modelo .. '.glb', 'file') then
        return nil
    end
    dream = motor
    mat4 = dream.mat4
    local self = setmetatable({}, TorreSitio)
    self.mundo = mundo
    self.datos = (mundo and mundo.datos) or TorreAsentamiento.datos() or {}
    self.conversor = conversor
    local t = plano.torre
    self.pie = { t[1], t[2], t[3] } -- px del juego
    local x, y, z = conversor:punto(t[1], t[2], t[3])
    self.origen = { x, y, z }
    -- El modelo va en metros y la escena en unidades de 10 m
    -- (batalla/dream/conversor.lua: 100 px por unidad).
    self.m = Conversor.escala * 10
    self.raiz = mat4.getTranslate(x, y, z):scale(self.m)
    self.puertasDe = {}
    for _, p in ipairs(self.datos.puertas or {}) do
        self.puertasDe[p.nombre] = p
    end
    self.girosDe = {}
    for _, g in ipairs(self.datos.giros or {}) do
        self.girosDe[g[1] or g.nombre] = g
    end
    if love.filesystem.getInfo(TorreSitio.materiales, 'directory') then
        BibliotecaPbr.cargar(dream, TorreSitio.materiales)
    end
    self.niveles = { self:cargarNivel(TorreSitio.modelo, color) }
    local lejos = self:cargarNivel(TorreSitio.modeloLejos, color)
    if lejos then
        self.niveles[2] = lejos
    end
    -- Alto de la torre (m), para medir la distancia al tramo más cercano.
    self.alto = 0
    for _, p in ipairs(self.niveles[1].piezas) do
        local esfera = p.malla.boundingSphere
        if esfera and esfera.size > 0 then
            local c, b = esfera.center, p.base
            local cy = b[5] * c.x + b[6] * c.y + b[7] * c.z + b[8]
            self.alto = math.max(self.alto, cy + esfera.size)
        end
    end
    self.alto = math.max(20, math.min(self.alto, 400))
    self.estado = {}
    self.reloj = 0
    self:prepararLuces()
    self:prepararBalizas()
    self:enlazarBalizas()
    print(string.format('TORRE en %.0f,%.0f (z %.1f m): %d niveles, %d vidrios, %d luces, %d balizas, %d puertas', t[1], t[2], t[3] / 10,
        #self.niveles, self.niveles[1].vidrios, #self.luces, #self.balizas, #(self.datos.puertas or {})))
    return self
end

--- Punto (x, y, z) m del modelo (x este, y norte, z arriba) en la escena.
function TorreSitio:aEscena(x, y, z)
    local m = self.m
    return self.origen[1] + x * m, self.origen[2] + z * m, self.origen[3] - y * m
end

--- Exponente de caída para que a `alcance` m la luz baje a 1/16 (la del
-- motor cae como 1 / (d + 1)^a, d en unidades de 10 m).
local function caida(alcance)
    local u = math.max(0.2, (alcance or 10) / 10)
    return math.max(2, math.min(8, math.log(16) / math.log(u + 1)))
end

function TorreSitio:prepararLuces()
    self.luces = {}
    for _, l in ipairs(self.datos.luces or {}) do
        local tipo = l[8] or 'techo'
        local x, y, z = self:aEscena(l[1], l[2], l[3])
        local luz = dream:newLight('point', dream.vec3(x, y, z), dream.vec3(l[4], l[5], l[6]), 0)
        luz:setAttenuation(caida(l[7]))
        local cono = TorreSitio.cono[tipo]
        if tipo == 'techo' then
            luz:setSpot(0, -1, 0, cono[1], cono[2])
        elseif tipo == 'foco' then
            -- Al pie de la fachada, hacia el eje de la torre 60 m más arriba.
            local ax, ay, az = self:aEscena(0, 0, l[3] + 60)
            luz:setSpot(ax - x, ay - y, az - z, cono[1], cono[2])
        end
        local b = TorreSitio.brillo[tipo] or { 1, 3 }
        self.luces[#self.luces + 1] = {
            luz = luz,
            tipo = tipo,
            x = x,
            y = y,
            z = z,
            brillo = b[1] * (b[2] / 10 + 1) ^ caida(l[7]),
        }
    end
    -- Las de relleno: mismo número de luces siempre que se esté cerca.
    self.apagadas = {}
    for k = 1, TorreSitio.lucesCerca do
        self.apagadas[k] = dream:newLight('point', dream.vec3(self.origen[1], self.origen[2] - 10, self.origen[3]), dream.vec3(0, 0, 0), 0)
    end
end

--- Un punto de luz por color de baliza (icosaedro con su emisión).
function TorreSitio:prepararBalizas()
    self.balizas = {}
    self.mallasBaliza = {}
    for _, b in ipairs(self.datos.balizas or {}) do
        local clave = string.format('%.2f,%.2f,%.2f', b[4], b[5], b[6])
        local malla = self.mallasBaliza[clave]
        if not malla then
            local m = Malla.nueva(60)
            m:icosaedro(0, 0, 0, 10, 10, { b[4], b[5], b[6] })
            malla = self.conversor:desdeMallaLocal(m:crear(), { nombre = 'torreBaliza', rugosidad = 1 })
            local emisiones = malla.emissions.buffer
            for k = 0, malla.emissions:getSize() - 1 do
                emisiones[k].x, emisiones[k].y, emisiones[k].z = 1, 1, 1
            end
            malla:setShadowVisibility(false)
            self.mallasBaliza[clave] = malla
        end
        local x, y, z = self:aEscena(b[1], b[2], b[3])
        -- La luz de la baliza, con el mismo destello (si torre.lua no la trae).
        self.balizas[#self.balizas + 1] = {
            x = x,
            y = y,
            z = z,
            ritmo = b[7] or 1,
            fase = (#self.balizas * 0.37) % 1,
            malla = malla,
            transformacion = mat4.getIdentity(),
        }
    end
end

--- Cada luz de tipo 'baliza' destella con la baliza más cercana.
function TorreSitio:enlazarBalizas()
    for _, l in ipairs(self.luces) do
        if l.tipo == 'baliza' then
            local mejor, dMejor = nil, math.huge
            for _, b in ipairs(self.balizas) do
                local d = (b.x - l.x) ^ 2 + (b.y - l.y) ^ 2 + (b.z - l.z) ^ 2
                if d < dMejor then
                    mejor, dMejor = b, d
                end
            end
            l.baliza = mejor
        end
    end
end

--- ¿Encendida la baliza en el instante `t`? (0..1 con bordes suaves).
local function destello(b, t)
    local f = (t * b.ritmo + b.fase) % 1
    local on = TorreSitio.encendidaBaliza
    local borde = math.min(0.08 * b.ritmo, on / 3)
    if f < borde then
        return f / borde
    elseif f < on - borde then
        return 1
    elseif f < on then
        return (on - f) / borde
    end
    return 0
end

--- Distancia (m) del ojo (px del juego) al eje de la torre, entre su pie y
-- su punta.
function TorreSitio:distancia(ex, ey, ez)
    local dx, dy = (ex - self.pie[1]) / 10, (ey - self.pie[2]) / 10
    local h = ez / 10 - self.pie[3] / 10
    local dz = 0
    if h < 0 then
        dz = h
    elseif h > self.alto then
        dz = h - self.alto
    end
    return math.sqrt(dx * dx + dy * dy + dz * dz)
end

--- Transformación de la pieza `p` este cuadro (puertas y giros).
function TorreSitio:transformar(p)
    if p.puerta and self.mundo then
        local d = self.mundo:desplazamiento(p.puerta.nombre)
        if d ~= p.corrido then
            p.corrido = d
            -- Ejes del glTF: x al este, z al sur.
            if p.puerta.eje == 'y' then
                p.transformacion = self.raiz * mat4.getTranslate(0, 0, -d) * p.base
            else
                p.transformacion = self.raiz * mat4.getTranslate(d, 0, 0) * p.base
            end
        end
    elseif p.giro then
        local v = p.giro.velocidad or p.giro[3] or 1
        p.transformacion = self.raiz * p.base * mat4.getRotateY(self.reloj * v)
    end
    return p.transformacion
end

function TorreSitio:dibujarNivel(nivel)
    for _, p in ipairs(nivel.piezas) do
        dream:draw(p.malla, self:transformar(p))
    end
end

function TorreSitio:dibujarTramado(nivel, paso)
    for _, c in ipairs(nivel.tramadas[paso]) do
        dream:draw(c.malla, self:transformar(c.pieza))
    end
end

--- Las luces de la torre al motor: las más cercanas al ojo (unidades de la
-- escena), siempre `lucesCerca` mientras se está cerca.
function TorreSitio:anadirLuces(ox, oy, oz, distancia, forzar)
    if #self.luces == 0 and #self.balizas == 0 then
        return
    end
    if distancia > TorreSitio.alcanceLuces and not forzar then
        return
    end
    local noche = Tono.noche or 0
    -- Se apagan poco a poco en los últimos 100 m (sin salto al alejarse).
    local lejos = forzar and 1 or math.max(0, math.min(1, (TorreSitio.alcanceLuces - distancia) / 100))
    local focos = math.max(0, math.min(1, (noche - 0.15) / 0.35))
    local candidatas = self.candidatas or {}
    self.candidatas = candidatas
    local n = 0
    for _, l in ipairs(self.luces) do
        local brillo = l.brillo
        if l.tipo == 'foco' then
            brillo = brillo * focos
        end
        if brillo > 0 then
            n = n + 1
            local peso = TorreSitio.peso[l.tipo] or 1
            l.d = ((l.x - ox) ^ 2 + (l.y - oy) ^ 2 + (l.z - oz) ^ 2) / (peso * peso)
            l.ahora = brillo
            candidatas[n] = l
        end
    end
    for k = #candidatas, n + 1, -1 do
        candidatas[k] = nil
    end
    table.sort(candidatas, function(a, b)
        return a.d < b.d
    end)
    for k = 1, TorreSitio.lucesCerca do
        local l = candidatas[k]
        if l then
            local brillo = l.ahora
            if l.tipo == 'baliza' and l.baliza then
                brillo = brillo * destello(l.baliza, self.reloj)
            end
            l.luz:setBrightness(brillo * lejos)
            dream:addLight(l.luz)
        else
            dream:addLight(self.apagadas[k])
        end
    end
end

--- Los puntos de luz de las balizas: encendidos o no según su ritmo, con
-- un tamaño mínimo en pantalla para que se vean de lejos.
function TorreSitio:dibujarBalizas(ox, oy, oz)
    local campo = dream.camera.fov and math.rad(dream.camera.fov) or math.rad(60)
    local alto = love.graphics.getHeight()
    local porPixel = 2 * math.tan(campo / 2) / math.max(alto, 1)
    for _, b in ipairs(self.balizas) do
        local f = destello(b, self.reloj)
        if f > 0.05 then
            local d = math.sqrt((b.x - ox) ^ 2 + (b.y - oy) ^ 2 + (b.z - oz) ^ 2)
            -- Radio en unidades de la escena (la malla mide 0,1: 1 m).
            local r = math.max(TorreSitio.radioBaliza * self.m, TorreSitio.pixelesBaliza * porPixel * d) * (0.6 + 0.4 * f)
            local s = r / (10 * Conversor.escala)
            b.transformacion = mat4.getTranslate(b.x, b.y, b.z):scale(s)
            dream:draw(b.malla, b.transformacion)
        end
    end
end

--- La torre desde el ojo (px del juego). `forzar`: con todas sus luces (al
-- compilar los sombreadores).
function TorreSitio:dibujar(ex, ey, ez, forzar)
    local ahora = love.timer.getTime()
    self.reloj = ahora - (self.inicio or ahora)
    self.inicio = self.inicio or ahora
    love.graphics.setColor(1, 1, 1, 1)
    local distancia = ex and self:distancia(ex, ey, ez) or 0
    local e = self.estado
    local deseado = 1
    if #self.niveles > 1 then
        local actual = e.nivel or 1
        local umbral = TorreSitio.distanciaLejos + (actual == 2 and -TorreSitio.margen or TorreSitio.margen)
        deseado = distancia > umbral and 2 or 1
    end
    local antes = e.nivel
    NivelDetalle.actualizar(e, deseado, ahora)
    if antes and e.nivel ~= antes then
        print(string.format('TORRE nivel %d a %.0f m', e.nivel, distancia))
    end
    if e.anterior then
        -- Fundido: el de antes entero y el nuevo apareciendo por tramado.
        self:dibujarNivel(self.niveles[e.anterior])
        self:dibujarTramado(self.niveles[e.nivel], e.paso)
    else
        self:dibujarNivel(self.niveles[e.nivel])
    end
    local ox, oy, oz = self.origen[1], self.origen[2], self.origen[3]
    if ex then
        ox, oy, oz = self.conversor:punto(ex, ey, ez)
    end
    self:anadirLuces(ox, oy, oz, distancia, forzar)
    self:dibujarBalizas(ox, oy, oz)
    if self.pantallas and e.nivel == 1 then
        local dt = self.ultimo and (ahora - self.ultimo) or 0
        self.pantallas:actualizar(dt, distancia, {
            luces = self.lucesActivas or #self.luces,
            balizas = #self.balizas,
            abierta = self.mundo and self.mundo.abierta and self.mundo:abierta(),
        })
    end
    self.ultimo = ahora
end

--- Imagen viva en las pantallas de la sala de control
-- (batalla/dream/torre_pantallas.lua). `datos`: { nacion, color, sitio, hora }.
function TorreSitio:ponerPantallas(datos)
    self.pantallas = require('batalla.dream.torre_pantallas').nueva(dream, self.niveles[1].piezas, datos)
    print(string.format('TORRE %d pantallas vivas', #self.pantallas.pantallas))
end

--- Nivel de detalle que se está dibujando (1 cerca, 2 lejos).
function TorreSitio:nivel()
    return self.estado.nivel or 1
end

return TorreSitio
