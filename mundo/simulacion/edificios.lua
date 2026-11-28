-- Edificios del asentamiento (el dueño, 28-nov: «desde la sala de control
-- podremos darle construir a diferentes cosas… cada construcción se spawneará
-- en cualquier posición dentro de ese recinto»). Se encargan desde el programa
-- Construcción de los PC de la torre (almacen/pc/programas/construccion.lua).
--
-- Módulo de `mundo/simulacion.lua` (`Edificios.instalar(Simulacion)`). Solo
-- estado y reglas, determinista y guardado con la partida: la simulación no
-- sabe dónde cae cada uno, solo su hueco (1, 2, 3...). El sitio de cada hueco
-- dentro del recinto lo pone el plano de la batalla (batalla/sitios/plano.lua,
-- `Plano:huecoEdificio`): llano, libre de calles, pista y torre.
--
-- En el estado, por ciudad:
--   c.edificios = { { tipo = 'hangar', hueco = 1, dias = 0 }, ... }
--   dias > 0: en obra (los que faltan); 0: terminado.
--
-- Lo que hace cada uno, terminado:
--   hangar        los aviones que se fabrican en esa ciudad salen en la
--                 mitad de días (cada día de obra cuenta doble).
--   fabricaRobots una línea más de fabricación en esa ciudad (las tandas de
--                 robots soldado y vehículos avanzan a la vez en una más).

local Ayudas = require('mundo.simulacion.ayudas')

local ordenadas = Ayudas.ordenadas

local Simulacion

local Edificios = {}

Edificios.reglas = {
    tipos = {
        hangar = {
            nombre = 'Hangar de aviones',
            descripcion = 'Los aviones de este asentamiento se fabrican en la mitad de días.',
            coste = { dinero = 600, metal = 120, petroleo = 10 },
            dias = 6,
            maximo = 2,
        },
        fabricaRobots = {
            nombre = 'Fábrica de robots',
            descripcion = 'Una línea más de fabricación de robots y vehículos en este asentamiento.',
            coste = { dinero = 800, metal = 160, petroleo = 15 },
            dias = 8,
            maximo = 3,
        },
    },
    -- Orden en el catálogo.
    orden = { 'fabricaRobots', 'hangar' },
    -- Huecos del recinto (los que pone el plano, batalla/sitios/plano.lua).
    huecos = 8,
}

--- Cuántos edificios de `tipo` tiene la ciudad (`terminados`: solo los hechos).
function Edificios.cuantos(c, tipo, terminados)
    local n = 0
    for _, b in ipairs(c.edificios or {}) do
        if b.tipo == tipo and (not terminados or b.dias <= 0) then
            n = n + 1
        end
    end
    return n
end

--- El primer hueco libre del recinto de `c`, o nil.
local function huecoLibre(c)
    local usado = {}
    for _, b in ipairs(c.edificios or {}) do
        usado[b.hueco] = true
    end
    for k = 1, Edificios.reglas.huecos do
        if not usado[k] then
            return k
        end
    end
    return nil
end

--- ¿Puede `nid` encargar un edificio `tipo` en la ciudad `cid`? true, o
-- false y el motivo: 'ciudad', 'tipo', 'maximo', 'sitio' o el recurso que falta.
function Edificios:puedeConstruir(nid, cid, tipo)
    local e = self.estado
    local n, c = e.naciones[nid], e.ciudades[cid]
    if not (n and c and c.nacion == nid) then
        return false, 'ciudad'
    end
    local regla = Edificios.reglas.tipos[tipo]
    if not regla then
        return false, 'tipo'
    end
    if Edificios.cuantos(c, tipo) >= regla.maximo then
        return false, 'maximo'
    end
    if not huecoLibre(c) then
        return false, 'sitio'
    end
    for recurso, cantidad in pairs(regla.coste) do
        if Simulacion.disponible(n, recurso) < cantidad then
            return false, recurso
        end
    end
    return true
end

--- Encarga el edificio (se paga al encargar). Devuelve el hueco, o false y
-- el motivo.
function Edificios:construirEdificio(nid, cid, tipo)
    local puede, motivo = self:puedeConstruir(nid, cid, tipo)
    if not puede then
        return false, motivo
    end
    local e = self.estado
    local regla = Edificios.reglas.tipos[tipo]
    Simulacion.pagar(e.naciones[nid], regla.coste)
    local c = e.ciudades[cid]
    local hueco = huecoLibre(c)
    c.edificios = c.edificios or {}
    c.edificios[#c.edificios + 1] = { tipo = tipo, hueco = hueco, dias = regla.dias }
    return hueco
end

--- Al terminar el día: un día menos en cada obra; al acabar, una noticia.
function Edificios:diaEdificios()
    local e = self.estado
    for _, cid in ipairs(ordenadas(e.ciudades)) do
        local c = e.ciudades[cid]
        for _, b in ipairs(c.edificios or {}) do
            if b.dias > 0 then
                b.dias = b.dias - 1
                if b.dias == 0 and c.nacion and e.naciones[c.nacion] then
                    local regla = Edificios.reglas.tipos[b.tipo]
                    self:noticia(string.format('%s: %s terminado en %s.', e.naciones[c.nacion].nombre, regla and regla.nombre or b.tipo, c.nombre or 'el asentamiento'))
                end
            end
        end
    end
end

--- Lo hecho de la obra de `b` (0 recién encargada, 1 terminada).
function Edificios.avance(b)
    local regla = Edificios.reglas.tipos[b.tipo]
    if (b.dias or 0) <= 0 or not regla then
        return 1
    end
    return math.max(0, 1 - b.dias / regla.dias)
end

--- Líneas de fabricación de más que dan las fábricas de robots de `c`.
function Edificios.lineasExtra(c)
    return Edificios.cuantos(c, 'fabricaRobots', true)
end

--- Días de obra de avión que avanza `c` en un día (2 con hangar).
function Edificios.ritmoAviones(c)
    return Edificios.cuantos(c, 'hangar', true) > 0 and 2 or 1
end

function Edificios.instalar(clase)
    Simulacion = clase
    clase.edificios = Edificios.reglas
    clase.Edificios = Edificios
    for _, nombre in ipairs({ 'puedeConstruir', 'construirEdificio', 'diaEdificios' }) do
        clase[nombre] = Edificios[nombre]
    end
end

return Edificios
