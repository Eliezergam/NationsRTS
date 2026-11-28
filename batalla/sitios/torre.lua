--- La torre del asentamiento en el mundo (Valeria): lo que ocupa sitio y
-- sus puertas automáticas. Los datos son los del modelo de Camila
-- (assets/batalla/torre/torre.lua, contrato en docs/torre-asentamiento.md):
-- cajas de colisión, puertas, luces, balizas y piezas que giran, en metros
-- con el pie del rascacielos en el origen (x este, y norte, z arriba).
--
-- Cada caja va al registro de colisiones de la batalla
-- (batalla/colisiones.lua) con las etiquetas `solido` y `cobertura`: los
-- robots no la atraviesan porque la tocan (sensores, ojos, cuerpo), no porque
-- sepan que es una torre. Las puertas son cajas con `puerta` además, que se
-- deslizan con la hoja: con la puerta abierta el hueco queda libre.
--
-- Las puertas se abren solas cuando algo se acerca a la entrada (un robot o
-- la cámara: `TorreAsentamiento:presencia`), siguen abiertas un momento
-- después y se cierran suaves.
--
--   local torre = TorreAsentamiento.nueva(plano, colisiones)
--   torre:presencia(x, y, z)       -- m, cada cuadro, por cada cosa cerca
--   torre:actualizar(dt)
--   torre:desplazamiento('puertaIzq') -- m que se ha corrido la hoja

local TorreAsentamiento = {}
TorreAsentamiento.__index = TorreAsentamiento

TorreAsentamiento.archivo = 'assets/batalla/torre/torre.lua'
-- Radio (m) alrededor del centro de las puertas en el que algo las abre, y
-- el alto que cuenta sobre el suelo de la entrada: la cámara libre vuela a
-- 6 m como poco (batalla/camara.lua, `alturaMinima`); un dron en lo alto no.
TorreAsentamiento.radioPresencia = 7
TorreAsentamiento.altoPresencia = 8
TorreAsentamiento.segundosAbrir = 1.1
TorreAsentamiento.segundosCerrar = 1.6
-- Segundos que siguen abiertas después de que se va lo último.
TorreAsentamiento.espera = 1.5

--- Los datos del modelo: el archivo de Camila o, si aún no está, el de
-- `TORRE_DATOS=<ruta absoluta>` (uno provisional, fuera del juego). nil si
-- no hay ninguno.
function TorreAsentamiento.datos()
    if love.filesystem.getInfo(TorreAsentamiento.archivo, 'file') then
        return love.filesystem.load(TorreAsentamiento.archivo)()
    end
    local ruta = os.getenv('TORRE_DATOS')
    if ruta then
        local f = io.open(ruta, 'r')
        if f then
            local texto = f:read('*a')
            f:close()
            local fn = assert(loadstring(texto, '@' .. ruta))
            return fn()
        end
    end
    return nil
end

--- Suavizado de la hoja: arranca y frena sin golpe.
local function suave(t)
    return t * t * (3 - 2 * t)
end

--- La torre del `plano` (Plano:asentamiento, `plano.torre` en px) con sus
-- colisiones puestas en `colisiones`. nil si el plano no tiene torre o no
-- hay datos del modelo.
function TorreAsentamiento.nueva(plano, colisiones)
    if not (plano and plano.torre) then
        return nil
    end
    local datos = TorreAsentamiento.datos()
    if not datos then
        print('TORRE sin datos de colisión (falta ' .. TorreAsentamiento.archivo .. ')')
        return nil
    end
    local self = setmetatable({}, TorreAsentamiento)
    self.datos = datos
    local t = plano.torre
    -- El pie en metros de los robots (y al norte: la del juego va al sur).
    self.ox = t[1] / 10
    self.oy = -t[2] / 10
    self.oz = t[3] / 10
    self.colisiones = colisiones
    self.cajas = {}
    for _, caja in ipairs(datos.colisiones or {}) do
        self.cajas[#self.cajas + 1] = self:ponerCaja(caja, { solido = true, cobertura = true })
    end
    self.puertas = {}
    local sx, sy, n = 0, 0, 0
    for _, p in ipairs(datos.puertas or {}) do
        local caja = datos.colisionesPuertas and datos.colisionesPuertas[p.nombre]
        local puerta = {
            nombre = p.nombre,
            eje = p.eje or 'x',
            recorrido = p.recorrido or 0,
            caja = caja,
        }
        if caja then
            puerta.colision = self:ponerCaja(caja, { solido = true, cobertura = true, puerta = true })
            puerta.x0 = puerta.colision.forma.x
            puerta.y0 = puerta.colision.forma.y
            sx, sy, n = sx + caja[1], sy + caja[2], n + 1
        end
        self.puertas[#self.puertas + 1] = puerta
        self.puertas[p.nombre] = puerta
    end
    -- Dónde se mira si hay alguien: el centro de las puertas (vale por fuera
    -- y por dentro) o, sin cajas de puerta, la entrada.
    local e = datos.entrada or { 0, 0, 0 }
    if n > 0 then
        self.centroX, self.centroY = self.ox + sx / n, self.oy + sy / n
    else
        self.centroX, self.centroY = self.ox + e[1], self.oy + e[2]
    end
    self.sueloEntrada = self.oz + (e[3] or 0)
    self.apertura = 0 -- 0 cerrada, 1 abierta (sin suavizar)
    self.esperando = 0
    self.alguien = false
    print(string.format('TORRE colisión: %d cajas y %d puertas en %.1f, %.1f m', #self.cajas, n, self.ox, self.oy))
    return self
end

--- Caja { cx, cy, cz, hx, hy, hz } del modelo puesta en el mundo.
function TorreAsentamiento:ponerCaja(caja, etiquetas)
    local forma = {
        tipo = 'caja',
        x = self.ox + caja[1],
        y = self.oy + caja[2],
        hx = caja[4],
        hy = caja[5],
        rumbo = 0,
        z0 = self.oz + caja[3] - caja[6],
        z1 = self.oz + caja[3] + caja[6],
    }
    return self.colisiones:poner(self, forma, etiquetas)
end

--- Algo en (x, y, z) m (un robot, la cámara): si está junto a la entrada,
-- las puertas se abren.
function TorreAsentamiento:presencia(x, y, z)
    local dx, dy = x - self.centroX, y - self.centroY
    local r = TorreAsentamiento.radioPresencia
    if dx * dx + dy * dy > r * r then
        return
    end
    if z and (z < self.sueloEntrada - 1 or z > self.sueloEntrada + TorreAsentamiento.altoPresencia) then
        return
    end
    self.alguien = true
end

--- Avanza las puertas `dt` s y mueve sus colisiones.
function TorreAsentamiento:actualizar(dt)
    -- Tras un cuadro largo (la carga), la hoja no salta de golpe.
    dt = math.min(dt, 0.1)
    if self.alguien then
        self.esperando = TorreAsentamiento.espera
    else
        self.esperando = math.max(0, self.esperando - dt)
    end
    self.alguien = false
    local antes = self.apertura
    if self.esperando > 0 then
        self.apertura = math.min(1, self.apertura + dt / TorreAsentamiento.segundosAbrir)
    else
        self.apertura = math.max(0, self.apertura - dt / TorreAsentamiento.segundosCerrar)
    end
    if self.apertura == antes then
        return
    end
    if antes == 0 or self.apertura == 0 or self.apertura == 1 then
        local que = self.apertura == 1 and 'abiertas' or self.apertura == 0 and 'cerradas' or antes == 0 and 'abriéndose' or 'cerrándose'
        print('TORRE puertas ' .. que)
    end
    for _, p in ipairs(self.puertas) do
        if p.colision then
            local d = self:desplazamiento(p.nombre)
            local x, y = p.x0, p.y0
            if p.eje == 'y' then
                y = y + d
            else
                x = x + d
            end
            self.colisiones:mover(p.colision, x, y)
        end
    end
end

--- Comprobación con números (`TORRE_DEPURAR=1`) contra el mundo físico
-- `fisica` (batalla/robots/fisica.lua): un rayo desde la entrada hacia el
-- centro de las puertas a 1,5 m del suelo tiene que tocar una puerta
-- cerrada; con las puertas abiertas, pasar por el hueco; y otro hacia la
-- fachada, a 8 m de la puerta, tocar la torre.
function TorreAsentamiento:comprobar(fisica)
    local e = self.datos.entrada or { 0, -10, 0 }
    local x, y = self.ox + e[1], self.oy + e[2]
    local z = self.sueloEntrada + 1.5
    local function rayo(tx, ty)
        local dx, dy = tx - x, ty - y
        local d, c = fisica:rayo(x, y, z, dx, dy, 0, 80)
        local que = 'nada'
        if c then
            que = c.etiquetas.puerta and 'puerta' or c.dueno == self and 'torre' or c.etiquetas.suelo and 'suelo' or 'otra cosa'
        end
        return d, que
    end
    local guardada = self.apertura
    self.apertura, self.esperando = 0, 0
    self:actualizar(0)
    local d1, q1 = rayo(self.centroX, self.centroY)
    self.apertura, self.esperando = 1, 1
    self.alguien = true
    self:actualizar(0)
    local d2, q2 = rayo(self.centroX, self.centroY)
    local d3, q3 = rayo(self.centroX + 8, self.centroY)
    print(string.format('TORRE rayo a las puertas cerradas: %s m, toca %s (esperado: puerta)', d1 and string.format('%.2f', d1) or '-', q1))
    print(string.format('TORRE rayo a las puertas abiertas: %s m, toca %s (esperado: más lejos, no la puerta)', d2 and string.format('%.2f', d2) or '-', q2))
    print(string.format('TORRE rayo a la fachada: %s m, toca %s (esperado: torre)', d3 and string.format('%.2f', d3) or '-', q3))
    self.apertura = guardada
end

-- Para quien camina (batalla/caminante.lua) ----------------------------------------

--- Todas las cajas que ocupan sitio, puertas incluidas (en su posición de
-- ahora), como formas del registro de colisiones (m).
function TorreAsentamiento:formas()
    if not self.listaFormas then
        local lista = {}
        for _, c in ipairs(self.cajas) do
            lista[#lista + 1] = c.forma
        end
        for _, p in ipairs(self.puertas) do
            if p.colision then
                lista[#lista + 1] = p.colision.forma
            end
        end
        self.listaFormas = lista
    end
    return self.listaFormas
end

--- Lo más alto que se pisa en (x, y) m con los pies a `zPies` m: la cara de
-- arriba de las cajas que no pasan de `paso` m sobre los pies (peldaños,
-- el zócalo, el suelo de las salas). nil si no hay ninguna debajo.
function TorreAsentamiento:pisoEn(x, y, zPies, paso)
    local mejor
    local tope = zPies + paso
    for _, f in ipairs(self:formas()) do
        if f.z1 <= tope and math.abs(x - f.x) <= f.hx and math.abs(y - f.y) <= f.hy then
            if not mejor or f.z1 > mejor then
                mejor = f.z1
            end
        end
    end
    return mejor
end

--- Saca el círculo de radio `radio` m en (x, y) de las cajas que cortan el
-- cuerpo (de `paso` m sobre los pies hasta `alto` m): paredes, mamparas,
-- mesas, puertas cerradas. Devuelve x, y.
function TorreAsentamiento:apartar(x, y, zPies, radio, alto, paso)
    for _, f in ipairs(self:formas()) do
        if f.z1 > zPies + paso and f.z0 < zPies + alto then
            local a, b = f.hx + radio, f.hy + radio
            local dx, dy = x - f.x, y - f.y
            if math.abs(dx) < a and math.abs(dy) < b then
                if a - math.abs(dx) < b - math.abs(dy) then
                    x = f.x + (dx >= 0 and a or -a)
                else
                    y = f.y + (dy >= 0 and b or -b)
                end
            end
        end
    end
    return x, y
end

--- Metros que se ha corrido la hoja `nombre` desde cerrada (con su signo).
function TorreAsentamiento:desplazamiento(nombre)
    local p = self.puertas[nombre]
    if not p then
        return 0
    end
    return p.recorrido * suave(self.apertura)
end

--- Fracción abierta (0..1, suavizada).
function TorreAsentamiento:abierta()
    return suave(self.apertura)
end

return TorreAsentamiento
