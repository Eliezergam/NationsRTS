-- Programa «Construcción» (el dueño, 28-nov): encargar edificios en el recinto
-- del asentamiento desde la sala de control de su torre, como la terminal del
-- capataz de un asentamiento: se elige el proyecto y el juego pone la obra en
-- un sitio libre del recinto. Solo está instalado en los PC de la torre
-- (`soloEn`), no en los del almacén.
--
-- A la izquierda el catálogo (mundo/simulacion/edificios.lua) con lo que hace
-- cada edificio, su coste y sus días; a la derecha los recursos de la nación,
-- el botón Construir, las obras en curso con su avance y lo ya construido.
-- Solo deja construir en un asentamiento propio.
--
-- Del ctx (batalla/dream/torre_pantallas.lua): `sim`, `ciudad` (id),
-- `nacion` (la dueña) y `jugador` (la nación del que juega).

local Dibujo = require('almacen.pc.dibujo')

local Construccion = {}

Construccion.titulo = 'Construcción'
Construccion.orden = 3
Construccion.soloEn = { 'torre' }
Construccion.ancho, Construccion.alto = 1000, 600

local ANCHO_LISTA = 420
local ALTO_TARJETA = 128
local Y_LISTA = 44

local VERDE = { 0.3, 0.78, 0.45 }
local AMBAR = { 0.9, 0.7, 0.25 }
local ROJO = { 1, 0.45, 0.35 }
local TENUE = { 0.55, 0.6, 0.6 }
local CLARO = { 0.93, 0.95, 0.95 }

local NOMBRE_RECURSO = { dinero = 'Dinero', metal = 'Metal', petroleo = 'Petróleo' }
local RECURSOS = { 'dinero', 'metal', 'petroleo' }
local MOTIVO = {
    ciudad = 'Este asentamiento no es tuyo.',
    maximo = 'Ya tienes el máximo de este edificio aquí.',
    sitio = 'No queda sitio libre en el recinto.',
    tipo = 'Edificio desconocido.',
    dinero = 'No alcanza el dinero.',
    metal = 'No alcanza el metal.',
    petroleo = 'No alcanza el petróleo.',
}

function Construccion.nuevo()
    return { elegido = 1, aviso = nil }
end

local function dentro(z, x, y)
    return x >= z[1] and x < z[1] + z[3] and y >= z[2] and y < z[2] + z[4]
end

local function reglas(ctx)
    return ctx.sim and ctx.sim.edificios
end

local function ciudadDe(ctx)
    return ctx.sim and ctx.ciudad and ctx.sim.estado.ciudades[ctx.ciudad]
end

local function botonConstruir(w)
    return { ANCHO_LISTA + 24, 214, 220, 46 }
end

local function boton(z, texto, color, activo)
    local g = love.graphics
    g.setColor(activo and color or { 0.22, 0.24, 0.25 })
    g.rectangle('fill', z[1], z[2], z[3], z[4], 5)
    g.setColor(activo and { 0.05, 0.06, 0.06 } or { 0.5, 0.53, 0.54 })
    g.setFont(Dibujo.letra('titulo', 22))
    g.printf(texto, z[1], z[2] + z[4] / 2 - 14, z[3], 'center')
end

--- Icono pequeño del edificio `tipo` en un cuadro de s px.
local function iconoEdificio(tipo, x, y, s)
    local g = love.graphics
    g.setColor(0.16, 0.2, 0.22)
    g.rectangle('fill', x, y, s, s, s * 0.12)
    g.setColor(0.8, 0.84, 0.86)
    if tipo == 'hangar' then
        -- Nave de techo curvo con su portón.
        g.arc('fill', x + s * 0.5, y + s * 0.72, s * 0.36, math.pi, 2 * math.pi)
        g.rectangle('fill', x + s * 0.14, y + s * 0.72, s * 0.72, s * 0.12)
        g.setColor(0.16, 0.2, 0.22)
        g.rectangle('fill', x + s * 0.32, y + s * 0.5, s * 0.36, s * 0.34)
    else
        -- Nave con dientes de sierra y chimenea.
        g.polygon('fill', x + s * 0.12, y + s * 0.84, x + s * 0.12, y + s * 0.5, x + s * 0.34, y + s * 0.36, x + s * 0.34, y + s * 0.5,
            x + s * 0.56, y + s * 0.36, x + s * 0.56, y + s * 0.5, x + s * 0.88, y + s * 0.5, x + s * 0.88, y + s * 0.84)
        g.rectangle('fill', x + s * 0.68, y + s * 0.18, s * 0.1, s * 0.32)
        g.setColor(0.25, 0.85, 0.95)
        g.rectangle('fill', x + s * 0.2, y + s * 0.62, s * 0.12, s * 0.1)
        g.rectangle('fill', x + s * 0.44, y + s * 0.62, s * 0.12, s * 0.1)
    end
end

function Construccion.dibujar(estado, ctx, w, h)
    local g = love.graphics
    Dibujo.fondo(w, h, 0.09, 0.095, 0.105)
    local r = reglas(ctx)
    local c = ciudadDe(ctx)
    if not (r and c) then
        g.setColor(TENUE)
        g.setFont(Dibujo.letra('dato', 15))
        g.print('Sin conexión con el asentamiento.', 20, 20)
        return
    end
    local propio = ctx.jugador and c.nacion == ctx.jugador
    -- El catálogo.
    g.setColor(0.07, 0.075, 0.08)
    g.rectangle('fill', 0, 0, ANCHO_LISTA, h)
    g.setColor(TENUE)
    g.setFont(Dibujo.letra('dato', 13))
    g.print('PROYECTOS · ' .. (c.nombre or 'ASENTAMIENTO'):upper(), 16, 14)
    estado.elegido = math.max(1, math.min(#r.orden, estado.elegido or 1))
    for k, tipo in ipairs(r.orden) do
        local regla = r.tipos[tipo]
        local y = Y_LISTA + (k - 1) * ALTO_TARJETA
        if k == estado.elegido then
            g.setColor(0.14, 0.2, 0.17)
            g.rectangle('fill', 6, y, ANCHO_LISTA - 12, ALTO_TARJETA - 8, 5)
        end
        iconoEdificio(tipo, 16, y + 10, 56)
        g.setColor(CLARO)
        g.setFont(Dibujo.letra('titulo', 22))
        g.print(regla.nombre, 84, y + 6)
        g.setColor(0.7, 0.74, 0.75)
        g.setFont(Dibujo.letra('dato', 12))
        g.printf(regla.descripcion, 84, y + 36, ANCHO_LISTA - 100, 'left')
        local hay = c.edificios and require('mundo.simulacion.edificios').cuantos(c, tipo) or 0
        g.setColor(TENUE)
        g.print(string.format('%d días de obra · aquí %d de %d', regla.dias, hay, regla.maximo), 84, y + 92)
    end
    -- El elegido.
    local tipo = r.orden[estado.elegido]
    local regla = r.tipos[tipo]
    local x0 = ANCHO_LISTA + 24
    g.setColor(CLARO)
    g.setFont(Dibujo.letra('titulo', 30))
    g.print(regla.nombre, x0, 12)
    -- Coste frente a lo que hay.
    local n = ctx.sim.estado.naciones[c.nacion]
    g.setFont(Dibujo.letra('dato', 15))
    for i, recurso in ipairs(RECURSOS) do
        local y = 60 + (i - 1) * 46
        local coste = regla.coste[recurso] or 0
        local hay = n and ctx.sim.disponible(n, recurso) or 0
        local col = Dibujo.colorRecurso[recurso]
        g.setColor(col)
        g.rectangle('fill', x0, y, 8, 34)
        g.setColor(CLARO)
        g.print(NOMBRE_RECURSO[recurso], x0 + 18, y)
        g.setColor(hay >= coste and VERDE or ROJO)
        g.print(string.format('cuesta %s · tienes %s', Dibujo.miles(coste), Dibujo.miles(hay)), x0 + 18, y + 18)
    end
    local puede, motivo = false, 'ciudad'
    if propio then
        puede, motivo = ctx.sim:puedeConstruir(ctx.jugador, ctx.ciudad, tipo)
    end
    boton(botonConstruir(w), 'Construir', VERDE, puede)
    g.setFont(Dibujo.letra('dato', 13))
    if estado.aviso then
        g.setColor(estado.avisoBueno and VERDE or ROJO)
        g.print(estado.aviso, x0 + 236, 228)
    elseif not puede then
        g.setColor(AMBAR)
        g.print(MOTIVO[motivo] or tostring(motivo), x0 + 236, 228)
    end
    -- Obras y edificios del recinto.
    local y = 284
    g.setColor(TENUE)
    g.setFont(Dibujo.letra('dato', 13))
    g.print('EN EL RECINTO', x0, y)
    y = y + 26
    local lista = c.edificios or {}
    if #lista == 0 then
        g.setColor(0.6, 0.64, 0.65)
        g.setFont(Dibujo.letra('dato', 15))
        g.print('Aún no hay nada construido: el recinto está vacío.', x0, y)
    end
    for _, b in ipairs(lista) do
        if y + 50 > h then
            break
        end
        local rb = r.tipos[b.tipo]
        iconoEdificio(b.tipo, x0, y, 40)
        g.setColor(CLARO)
        g.setFont(Dibujo.letra('titulo', 20))
        g.print(rb and rb.nombre or b.tipo, x0 + 52, y - 2)
        g.setFont(Dibujo.letra('dato', 13))
        if b.dias > 0 then
            local total = rb and rb.dias or b.dias
            local f = 1 - b.dias / total
            g.setColor(AMBAR)
            g.print(string.format('En obra · hueco %d · faltan %d días', b.hueco, b.dias), x0 + 52, y + 22)
            g.setColor(0.15, 0.17, 0.18)
            g.rectangle('fill', x0 + 380, y + 24, w - x0 - 400, 12, 3)
            g.setColor(AMBAR)
            g.rectangle('fill', x0 + 380, y + 24, (w - x0 - 400) * f, 12, 3)
        else
            g.setColor(VERDE)
            g.print(string.format('Terminado · hueco %d', b.hueco), x0 + 52, y + 22)
        end
        y = y + 54
    end
end

function Construccion.raton(estado, ctx, accion, x, y, boton)
    if accion ~= 'pulsar' then
        return
    end
    local r = reglas(ctx)
    if not r then
        return
    end
    if x < ANCHO_LISTA then
        local k = math.floor((y - Y_LISTA) / ALTO_TARJETA) + 1
        if r.orden[k] then
            estado.elegido = k
            estado.aviso = nil
        end
        return
    end
    local w = ctx.anchoVentana or Construccion.ancho
    if dentro(botonConstruir(w), x, y) then
        local tipo = r.orden[estado.elegido]
        local c = ciudadDe(ctx)
        if not (c and ctx.jugador and c.nacion == ctx.jugador) then
            estado.aviso, estado.avisoBueno = MOTIVO.ciudad, false
            return
        end
        local hueco, motivo = ctx.sim:ejecutar({ tipo = 'construirEdificio', nacion = ctx.jugador, ciudad = ctx.ciudad, edificio = tipo })
        if hueco then
            estado.aviso, estado.avisoBueno = 'Obra empezada en el hueco ' .. tostring(hueco) .. '.', true
        else
            estado.aviso, estado.avisoBueno = MOTIVO[motivo] or 'No se pudo construir.', false
        end
    end
end

function Construccion.icono(x, y, s)
    local g = love.graphics
    g.setColor(0.85, 0.55, 0.15)
    g.rectangle('fill', x, y, s, s, s * 0.18)
    -- Una grúa torre.
    g.setColor(0.12, 0.1, 0.08)
    g.rectangle('fill', x + s * 0.3, y + s * 0.2, s * 0.08, s * 0.62)
    g.rectangle('fill', x + s * 0.14, y + s * 0.2, s * 0.7, s * 0.07)
    g.rectangle('fill', x + s * 0.22, y + s * 0.82, s * 0.24, s * 0.06)
    g.setLineWidth(math.max(1, s * 0.03))
    g.line(x + s * 0.74, y + s * 0.27, x + s * 0.74, y + s * 0.52)
    g.rectangle('fill', x + s * 0.68, y + s * 0.52, s * 0.12, s * 0.1)
    g.setLineWidth(1)
end

return Construccion
