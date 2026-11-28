-- Las pantallas de la sala de control de la torre del asentamiento
-- (docs/torre-asentamiento.md): el muro de `pantallaMuro1..10` y los monitores
-- de los puestos `pantallaPC1..8`, con imagen viva emisiva como las de la sala
-- del almacén (almacen/sala.lua). Cada pantalla del modelo tiene la UV entera
-- (0..1), así que cada una lleva su propio lienzo.
--
-- Los monitores de los puestos son ordenadores de verdad, los mismos del
-- almacén (almacen/pc/ordenador.lua, con todos sus programas y archivos):
-- lo que se deja abierto se guarda en la memoria de la nación dueña
-- (almacen/memoria.lua, `ordenadoresTorre`). El muro enseña el nombre y el
-- color de la nación, el sitio, la hora y el estado de la torre; el mapa es
-- el de la capital del almacén.

local Ordenador = require('almacen.pc.ordenador')
local Memoria = require('almacen.memoria')
local Almacen = require('almacen.almacen')

local TorrePantallas = {}
TorrePantallas.__index = TorrePantallas

local MAPA = 'assets/almacen/mapa_capital.png'
local LETRA_TITULO = 'assets/fuentes/BarlowCondensed-SemiBold.ttf'
local LETRA_DATO = 'assets/fuentes/JetBrainsMono-SemiBold.ttf'

-- Tamaño de los lienzos (px): el muro grande 2,2 x 1,25 m, los laterales
-- 1,6 x 1,25 m y los monitores de 27" a 16:9.
TorrePantallas.ladoMuro = { 704, 400 }
TorrePantallas.ladoLateral = { 512, 400 }
TorrePantallas.ladoMonitor = { 512, 288 }
-- Cada cuánto se repintan (s) el muro y los ordenadores, y desde qué
-- distancia (m) dejan de hacerlo.
TorrePantallas.refresco = 0.25
TorrePantallas.refrescoPC = 0.5
TorrePantallas.distanciaMaxima = 120
-- Brillo (factor de emisión del motor), como el almacén.
TorrePantallas.brilloMuro = 1.6
TorrePantallas.brilloMonitores = 1.8
-- El mapa del muro: foto en vivo del mapa 2D (Mundo:dibujarFoto) alrededor
-- del asentamiento, con el zoom del mapa de cerca, cada `refrescoMapa` s.
TorrePantallas.zoomMapa = 0.14
TorrePantallas.refrescoMapa = 1

local VERDE = { 0.35, 0.95, 0.55 }
local AMBAR = { 0.95, 0.75, 0.25 }
local CIAN = { 0.35, 0.85, 1.0 }
local TENUE = { 0.55, 0.65, 0.7 }

--- Material emisivo con `lienzo` para todas las mallas de las piezas dadas.
local function materialPantalla(dream, nombre, lienzo, brillo)
    local material = dream:newMaterial(nombre)
    material:setColor(0.01, 0.01, 0.012, 1)
    material:setRoughness(0.25)
    material:setMetallic(0)
    material:setEmissionTexture(lienzo)
    material:setEmissionFactor(brillo, brillo, brillo)
    return material
end

local function fondo(w, h)
    local g = love.graphics
    g.clear(0.03, 0.045, 0.055, 1)
    g.setColor(0.06, 0.09, 0.1, 1)
    for x = 0, w, 32 do
        g.line(x, 0, x, h)
    end
    for y = 0, h, 32 do
        g.line(0, y, w, y)
    end
end

local function marco(w, h, titulo, letra, color)
    local g = love.graphics
    g.setColor(color[1], color[2], color[3], 0.9)
    g.rectangle('fill', 0, 0, w, 34)
    g.setColor(0.02, 0.03, 0.035, 1)
    g.setFont(letra)
    g.print(titulo, 12, 3)
end

--- `dream`: el motor; `piezas`: las del nivel de cerca de la torre
-- (TorreSitio:cargarNivel); `datos`: { nacion, color, sitio }.
function TorrePantallas.nueva(dream, piezas, datos)
    local self = setmetatable({}, TorrePantallas)
    self.datos = datos or {}
    self.pantallas = {}
    self.reloj = 0
    self.espera = 0
    local g = love.graphics
    self.letras = {
        titulo = g.newFont(LETRA_TITULO, 26),
        grande = g.newFont(LETRA_TITULO, 64),
        dato = g.newFont(LETRA_DATO, 17),
        chico = g.newFont(LETRA_DATO, 13),
    }
    if love.filesystem.getInfo(MAPA, 'file') then
        self.mapa = g.newImage(MAPA, { mipmaps = true })
    end
    local porNombre = {}
    for _, p in ipairs(piezas) do
        local nombre = p.objeto
        local tipo, k = nombre:match('^pantalla(Muro)(%d+)$')
        if not tipo then
            tipo, k = nombre:match('^pantalla(PC)(%d+)$')
        end
        if tipo then
            local clave = tipo .. k
            local pantalla = porNombre[clave]
            if not pantalla then
                k = tonumber(k)
                local pc = tipo == 'PC' and self:ordenador(k) or nil
                local lado
                if tipo == 'PC' then
                    lado = TorrePantallas.ladoMonitor
                elseif k <= 6 then
                    lado = TorrePantallas.ladoMuro
                else
                    lado = TorrePantallas.ladoLateral
                end
                local lienzo = pc and pc:getLienzo() or g.newCanvas(lado[1], lado[2], { mipmaps = 'auto' })
                local brillo = tipo == 'PC' and TorrePantallas.brilloMonitores or TorrePantallas.brilloMuro
                pantalla = {
                    tipo = tipo,
                    k = k,
                    pc = pc,
                    lienzo = lienzo,
                    material = materialPantalla(dream, 'torrePantalla' .. clave .. 'Viva', lienzo, brillo),
                }
                porNombre[clave] = pantalla
                self.pantallas[#self.pantallas + 1] = pantalla
            end
            p.malla:setMaterial(pantalla.material)
        end
    end
    table.sort(self.pantallas, function(a, b)
        if a.tipo ~= b.tipo then
            return a.tipo < b.tipo
        end
        return a.k < b.k
    end)
    self:pintar()
    self:pintarOrdenadores()
    return self
end

--- El ordenador del puesto `k`, con lo que se dejó abierto (la primera vez,
-- lo mismo que el puesto del almacén de ese número).
function TorrePantallas:ordenador(k)
    local id = self.datos.nacionId
    if not id then
        return nil
    end
    local memoria = Memoria.de(id)
    memoria.ordenadoresTorre = memoria.ordenadoresTorre or {}
    local guardados = memoria.ordenadoresTorre
    local nuevo = not guardados[k]
    local pc = Ordenador.nuevo(k, guardados[k], 'torre')
    guardados[k] = pc.datos
    if nuevo then
        local inicio = require('almacen.sala').inicioPC or {}
        local abrir = inicio[(k - 1) % #inicio + 1] or {}
        for _, v in ipairs(abrir) do
            pc:abrir(v[1], v[2], v[3], v[4], v[5], v[6])
        end
    end
    self.ordenadores = self.ordenadores or {}
    self.ordenadores[#self.ordenadores + 1] = pc
    self.porPuesto = self.porPuesto or {}
    self.porPuesto[k] = pc
    return pc
end

--- Repinta si toca (`dt` s) y la cámara está a menos de `distancia` m.
function TorrePantallas:actualizar(dt, distancia, estadoTorre)
    self.reloj = self.reloj + dt
    self.espera = self.espera - dt
    self.esperaPC = (self.esperaPC or 0) - dt
    self.estadoTorre = estadoTorre
    for _, pc in ipairs(self.ordenadores or {}) do
        pc:actualizar(dt)
    end
    if distancia and distancia > TorrePantallas.distanciaMaxima then
        return
    end
    if self.esperaPC <= 0 then
        self.esperaPC = TorrePantallas.refrescoPC
        self:pintarOrdenadores()
    end
    if self.espera > 0 then
        return
    end
    self.espera = TorrePantallas.refresco
    self:pintar()
end

--- Los escritorios de los puestos con los datos de la nación dueña (los
-- mismos que leen en el almacén). El que se está usando
-- (batalla/torre_uso_pc.lua) lo pinta él cada cuadro.
function TorrePantallas:pintarOrdenadores()
    if not self.ordenadores then
        return
    end
    local almacen = self.datos.nacionId and Almacen.getDeNacion(self.datos.nacionId)
    self.ctxPC = {
        partida = almacen and almacen:getPartida() or nil,
        misiles = almacen and almacen:getMisiles() or 0,
        capacidad = almacen and almacen:getCapacidad() or 0,
        reloj = self.reloj,
        -- El asentamiento y quién juega (almacen/pc/programas/construccion.lua).
        sim = self.datos.mundo and self.datos.mundo.sim,
        ciudad = self.datos.ciudad,
        nacion = self.datos.nacionId,
        jugador = self.datos.jugador,
    }
    for _, pc in ipairs(self.ordenadores) do
        if not pc.enUso then
            pc:pintar(self.ctxPC)
        end
    end
end

--- Vuelve a pintar un ordenador con los datos de la última lectura.
function TorrePantallas:pintarOrdenador(pc)
    if not self.ctxPC then
        self:pintarOrdenadores()
    end
    self.ctxPC.reloj = self.reloj
    pc:pintar(self.ctxPC)
end

--- Foto del mapa 2D para el bloque de 3 x 2 del muro (nil si no hay mundo).
function TorrePantallas:fotoMapa()
    local d = self.datos
    if not (d.mundo and d.mapaX) then
        return nil
    end
    if (self.reloj - (self.fotoHecha or -math.huge)) < TorrePantallas.refrescoMapa and self.foto then
        return self.foto
    end
    if not self.foto then
        local w, h = TorrePantallas.ladoMuro[1] * 3, TorrePantallas.ladoMuro[2] * 2
        self.foto = love.graphics.newCanvas(w, h)
    end
    self.fotoHecha = self.reloj
    if not d.mundo:dibujarFoto(self.foto, d.mapaX, d.mapaY, TorrePantallas.zoomMapa) then
        self.foto = nil
    end
    return self.foto
end

function TorrePantallas:pintar()
    local g = love.graphics
    self.mapaVivo = self:fotoMapa()
    g.push('all')
    g.setShader()
    g.setBlendMode('alpha')
    for _, p in ipairs(self.pantallas) do
        if p.pc then
            goto siguiente
        end
        g.setCanvas(p.lienzo)
        g.origin()
        local w, h = p.lienzo:getDimensions()
        fondo(w, h)
        if p.tipo == 'PC' then
            self:pintarMonitor(p.k, w, h)
        else
            self:pintarMuro(p.k, w, h)
        end
        ::siguiente::
    end
    g.pop()
end

--- Hora del día del reloj del juego como texto (hh:mm).
local function horaTexto(fraccion)
    if not fraccion then
        return os.date('%H:%M')
    end
    local minutos = math.floor(fraccion * 24 * 60) % (24 * 60)
    return string.format('%02d:%02d', math.floor(minutos / 60), minutos % 60)
end

function TorrePantallas:pintarMuro(k, w, h)
    local g = love.graphics
    local L = self.letras
    local d = self.datos
    local color = d.color or CIAN
    local t = self.reloj
    if k <= 6 then
        -- El mapa entero en el bloque de 3 x 2 del centro (1..3 arriba, 4..6
        -- abajo, de oeste a este), con un barrido de radar desde su centro.
        local col = (k - 1) % 3
        local fila = k <= 3 and 0 or 1
        local mapa = self.mapaVivo or self.mapa
        if mapa then
            local iw, ih = mapa:getDimensions()
            local s = math.max(w * 3 / iw, h * 2 / ih)
            g.setColor(1, 1, 1, 1)
            g.draw(mapa, -col * w + (w * 3 - iw * s) / 2, -fila * h + (h * 2 - ih * s) / 2, 0, s, s)
        end
        local cx, cy = w * 1.5 - col * w, h - fila * h
        local a = t * 0.6
        g.setColor(color[1], color[2], color[3], 0.35)
        g.setLineWidth(3)
        g.line(cx, cy, cx + math.cos(a) * w * 3, cy + math.sin(a) * w * 3)
        g.setLineWidth(1)
        if k == 1 then
            marco(w, h, 'MAPA · ' .. (d.sitio or 'ASENTAMIENTO'):upper(), L.titulo, color)
        end
    elseif k == 7 then
        marco(w, h, 'NACIÓN', L.titulo, color)
        g.setColor(color[1], color[2], color[3], 1)
        g.setFont(L.grande)
        g.printf((d.nacion or '?'):upper(), 20, 70, w - 40, 'left')
        g.setColor(TENUE)
        g.setFont(L.dato)
        g.print('Torre de control del asentamiento', 22, 160)
        g.print('Hora local  ' .. horaTexto(d.hora and d.hora()), 22, 190)
        g.setColor(VERDE)
        g.print('ENLACE CON LA CAPITAL  ACTIVO', 22, 230)
    elseif k == 8 then
        marco(w, h, 'TORRE', L.titulo, CIAN)
        local e = self.estadoTorre or {}
        g.setFont(L.dato)
        local filas = {
            { 'Luces encendidas', tostring(e.luces or 0) },
            { 'Balizas de la antena', tostring(e.balizas or 0) },
            { 'Puertas', e.abierta and 'ABIERTAS' or 'CERRADAS' },
            { 'Climatización', 'EN MARCHA' },
            { 'Servidores', '20 / 20' },
        }
        for i, f in ipairs(filas) do
            local y = 50 + (i - 1) * 46
            g.setColor(TENUE)
            g.print(f[1], 22, y)
            g.setColor(i == 3 and AMBAR or VERDE)
            g.printf(f[2], 0, y, w - 22, 'right')
        end
    else
        -- Laterales del este (9 y 10): carga de los servidores y red en curvas.
        marco(w, h, k == 9 and 'CARGA DE SERVIDORES' or 'RED', L.titulo, CIAN)
        local base = k * 1.7
        g.setColor(CIAN[1], CIAN[2], CIAN[3], 0.9)
        g.setLineWidth(2)
        local puntos = {}
        for i = 0, 40 do
            local x = 14 + i / 40 * (w - 28)
            local v = 0.5 + 0.25 * math.sin(base + t * 0.8 + i * 0.35) + 0.15 * math.sin(base * 2 + t * 1.9 + i * 0.9)
            puntos[#puntos + 1] = x
            puntos[#puntos + 1] = h - 24 - v * (h - 90)
        end
        g.line(puntos)
        g.setLineWidth(1)
        g.setColor(TENUE)
        g.setFont(L.chico)
        for i = 0, 3 do
            local y = 50 + i * (h - 80) / 3
            g.line(14, y, w - 14, y)
        end
    end
end

-- Lo que enseña cada puesto: una consola con su registro.
local REGISTRO = {
    'enlace capital ............ ok',
    'balizas antena ............ ok',
    'climatizacion sala ........ 21.4 C',
    'servidores en linea ....... 20',
    'cola de obras ............. vacia',
    'recinto ................... libre',
    'radar ..................... girando',
    'puertas principales ....... auto',
}

function TorrePantallas:pintarMonitor(k, w, h)
    local g = love.graphics
    local L = self.letras
    local d = self.datos
    local color = d.color or CIAN
    g.setColor(0.08, 0.1, 0.12, 1)
    g.rectangle('fill', 0, 0, w, 26)
    g.setColor(color[1], color[2], color[3], 1)
    g.rectangle('fill', 0, 0, 8, 26)
    g.setFont(L.chico)
    g.setColor(0.85, 0.9, 0.9)
    g.print(string.format('PUESTO %d · %s', k, (d.nacion or '?'):upper()), 16, 5)
    g.printf(horaTexto(d.hora and d.hora()), 0, 5, w - 10, 'right')
    local lineas = math.floor((h - 40) / 18)
    local paso = math.floor(self.reloj * 1.5) + k * 3
    for i = 0, lineas - 1 do
        local texto = REGISTRO[((paso + i) % #REGISTRO) + 1]
        g.setColor(i == lineas - 1 and VERDE or TENUE)
        g.print('> ' .. texto, 12, 34 + i * 18)
    end
    -- Cursor que parpadea.
    if math.floor(self.reloj * 2) % 2 == 0 then
        g.setColor(VERDE)
        g.rectangle('fill', 12, 34 + lineas * 18, 9, 14)
    end
end

return TorrePantallas
