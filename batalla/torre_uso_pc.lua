-- Usar un ordenador de la sala de control de la torre del asentamiento, como
-- los del almacén (almacen/pc/uso.lua): a pie (V), delante de un monitor sale
-- «E · Usar ordenador»; con E la vista se acerca a la pantalla y, al llegar,
-- la pantalla del PC pasa a ser la nuestra: ratón y teclado van a su
-- escritorio (almacen/pc/ordenador.lua). Con Esc se sale al revés y se sigue
-- caminando donde se estaba.
--
-- Dónde está cada monitor lo dice el modelo (assets/batalla/torre/torre.lua,
-- `puestos`: centro de la pantalla en m, hacia dónde mira y su alto); los
-- ordenadores son los de las pantallas de la torre
-- (batalla/dream/torre_pantallas.lua).

local Ordenador = require('almacen.pc.ordenador')

local TorreUsoPC = {}
TorreUsoPC.__index = TorreUsoPC

TorreUsoPC.cerca = 1.6 -- m del ojo a la pantalla para que salga la tecla
TorreUsoPC.acercar = 0.75 -- s de viaje de la vista
TorreUsoPC.fundido = 0.25 -- s del fundido entre la sala y la pantalla
-- Distancia a la que la pantalla llena la vista (el monitor de 27": 0,392 m
-- de alto, como el del almacén).
TorreUsoPC.distanciaFinal = 0.33
TorreUsoPC.teclaUsar = 'e'

--- `escena`: la de la batalla en 3D (batalla/dream/escena.lua), con su
-- torre (`torre`, batalla/sitios/torre.lua) y sus pantallas
-- (`torreSitio.pantallas`).
function TorreUsoPC.nuevo(escena)
    local datos = escena.torre and escena.torre.datos
    if not (datos and datos.puestos and #datos.puestos > 0) then
        return nil
    end
    local self = setmetatable({}, TorreUsoPC)
    self.escena = escena
    self.torre = escena.torre
    self.puestos = datos.puestos
    self.estado = nil -- nil, 'entrando', 'dentro' o 'saliendo'
    self.t = 0
    self.letraAviso = love.graphics.newFont('assets/fuentes/BarlowCondensed-SemiBold.ttf', 26)
    return self
end

local function pantallas(self)
    local ts = self.escena.torreSitio
    return ts and ts.pantallas
end

--- El ordenador del puesto `k`, o nil.
function TorreUsoPC:ordenador(k)
    local p = pantallas(self)
    return p and p.porPuesto and p.porPuesto[k]
end

--- Centro de la pantalla del puesto `k` en px del juego (x, y, z) y hacia
-- dónde mira (nx, ny en px del juego).
function TorreUsoPC:pantalla(k)
    local q = self.puestos[k]
    local t = self.torre
    return (t.ox + q[1]) * 10, -(t.oy + q[2]) * 10, (t.oz + q[3]) * 10, q[4], -q[5]
end

--- El puesto delante del que se está a pie (número), o nil. También vale
-- con la cámara libre de la visita: se vuela hasta el monitor y se usa
-- igual que en el almacén (el dueño, 28-nov).
function TorreUsoPC:getCerca()
    local ex, ey, ez
    local c = self.escena.caminante
    if c then
        if c.fijo then
            return nil
        end
        ex, ey, ez = c:ojo()
    elseif self.escena.camara then
        ex, ey, ez = self.escena.camara:ojo()
    else
        return nil
    end
    local mejor, mejorD
    for k = 1, #self.puestos do
        if self:ordenador(k) then
            local x, y, z, nx, ny = self:pantalla(k)
            local dx, dy, dz = ex - x, ey - y, ez - z
            local d = math.sqrt(dx * dx + dy * dy + dz * dz) / 10
            -- Por delante de la pantalla (del lado al que mira).
            if dx * nx + dy * ny > 0 and d <= TorreUsoPC.cerca and (not mejorD or d < mejorD) then
                mejor, mejorD = k, d
            end
        end
    end
    return mejor
end

function TorreUsoPC:getActivo()
    return self.estado ~= nil
end

--- `true` cuando la pantalla del PC tapa toda la vista.
function TorreUsoPC:getTapaTodo()
    return self.estado == 'dentro' and self.t >= TorreUsoPC.fundido
end

local function suave(f)
    f = math.max(0, math.min(1, f))
    return f * f * (3 - 2 * f)
end

local function angulo(a)
    return (a + math.pi) % (2 * math.pi) - math.pi
end

--- Pone la vista en la fracción `f` del camino entre donde estaba y delante
-- de la pantalla, mirándola de frente.
function TorreUsoPC:colocarVista(f)
    local a = self.desde
    local x, y, z, nx, ny = self:pantalla(self.puesto)
    -- Distancia a la que la pantalla llena la vista: con la cámara libre el
    -- campo es de 40° (no el de 65° del almacén), así que hace falta algo
    -- más de medio metro.
    local d
    if self.caminante then
        d = TorreUsoPC.distanciaFinal * 10
    else
        local alto = (self.puestos[self.puesto][6] or 0.392)
        d = (alto / 2) / math.tan(require('batalla.camara').campo / 2) * 10
    end
    local bx, by = x + nx * d, y + ny * d
    -- La cámara mira hacia (-cos, -sin) del rumbo: hacia la pantalla, (-nx, -ny).
    local rumboFinal = math.atan2(ny, nx)
    local rumbo = a.rumbo + angulo(rumboFinal - a.rumbo) * f
    local inclinacion = a.inclinacion * (1 - f)
    if self.caminante then
        local fijo = self.escena.caminante.fijo
        fijo.x = a.x + (bx - a.x) * f
        fijo.y = a.y + (by - a.y) * f
        fijo.z = a.z + (z - a.z) * f
        fijo.rumbo = rumbo
        fijo.inclinacion = inclinacion
    else
        self.escena.camara:ponerOjo(
            a.x + (bx - a.x) * f,
            a.y + (by - a.y) * f,
            a.z + (z - a.z) * f,
            rumbo,
            inclinacion
        )
    end
end

function TorreUsoPC:entrar(k)
    local c = self.escena.caminante
    if c then
        local ex, ey, ez = c:ojo()
        self.desde = { x = ex, y = ey, z = ez, rumbo = c.rumbo, inclinacion = c.inclinacion }
        c.fijo = {}
        c.vx, c.vy = 0, 0
        self.caminante = true
    else
        local camara = self.escena.camara
        local ex, ey, ez = camara:ojo()
        self.desde = { x = ex, y = ey, z = ez, rumbo = camara.rumbo, inclinacion = camara.inclinacion }
        if self.escena.liberarRaton then
            self.escena:liberarRaton()
        end
        camara:bloquear(true)
        camara.cercaFija = require('batalla.camara').cercaPie
        self.caminante = false
    end
    self.puesto = k
    self.pc = self:ordenador(k)
    self.estado = 'entrando'
    self.t = 0
    self:colocarVista(0)
    self.repetir = love.keyboard.hasKeyRepeat()
    love.keyboard.setKeyRepeat(true)
    love.mouse.setRelativeMode(false)
    self.pc:setEnUso(true)
    self.pc.cursor = { Ordenador.ancho / 2, Ordenador.alto / 2 }
end

function TorreUsoPC:salir()
    if self.estado == 'dentro' then
        self.estado = 'saliendo'
        self.t = 0
    end
end

local function terminar(self)
    self.estado = nil
    love.keyboard.setKeyRepeat(self.repetir or false)
    love.mouse.setVisible(true)
    self.pc:setEnUso(false)
    local c = self.escena.caminante
    if c then
        c.fijo = nil
        c.rumbo, c.inclinacion = self.desde.rumbo, self.desde.inclinacion
        love.mouse.setRelativeMode(true)
    else
        local camara = self.escena.camara
        if camara then
            camara.cercaFija = nil
            camara:ponerOjo(self.desde.x, self.desde.y, self.desde.z,
                self.desde.rumbo, self.desde.inclinacion)
            camara:bloquear(false)
        end
    end
end

function TorreUsoPC:actualizar(dt)
    if not self.estado then
        return
    end
    -- Si se dejó de ir a pie o la escena ya no está, se suelta el PC.
    if not self.escena.caminante and not self.escena.camara then
        self.estado = nil
        love.keyboard.setKeyRepeat(self.repetir or false)
        love.mouse.setVisible(true)
        self.pc:setEnUso(false)
        return
    end
    self.t = self.t + dt
    if self.estado == 'entrando' then
        self:colocarVista(suave(self.t / TorreUsoPC.acercar))
        if self.t >= TorreUsoPC.acercar then
            self.estado = 'dentro'
            self.t = 0
            love.mouse.setVisible(false)
            self.desdeDentro = love.timer.getTime()
        end
    elseif self.estado == 'dentro' then
        self:colocarVista(1)
    elseif self.estado == 'saliendo' then
        love.mouse.setVisible(true)
        self:colocarVista(1 - suave((self.t - TorreUsoPC.fundido) / TorreUsoPC.acercar))
        if self.t >= TorreUsoPC.fundido + TorreUsoPC.acercar then
            terminar(self)
            return
        end
    end
    -- La pantalla en uso se pinta cada cuadro (las demás, cada 0,5 s).
    local p = pantallas(self)
    if p then
        p:pintarOrdenador(self.pc)
    end
end

-- Dónde va el lienzo del PC en la ventana: escala y esquina.
local function encaje()
    local W, H = love.graphics.getDimensions()
    local s = math.min(W / Ordenador.ancho, H / Ordenador.alto)
    return s, (W - Ordenador.ancho * s) / 2, (H - Ordenador.alto * s) / 2
end

--- Encima de la escena: la pantalla del PC (con su fundido) o el aviso de
-- la tecla.
function TorreUsoPC:dibujar()
    local g = love.graphics
    g.push('all')
    g.origin()
    local W, H = g.getDimensions()
    if self.estado then
        local alfa = 0
        if self.estado == 'entrando' then
            alfa = suave((self.t - (TorreUsoPC.acercar - TorreUsoPC.fundido)) / TorreUsoPC.fundido)
        elseif self.estado == 'dentro' then
            alfa = 1
        elseif self.estado == 'saliendo' then
            alfa = 1 - suave(self.t / TorreUsoPC.fundido)
        end
        if alfa > 0 then
            local s, ox, oy = encaje()
            g.setColor(0, 0, 0, alfa)
            g.rectangle('fill', 0, 0, W, H)
            g.setColor(1, 1, 1, alfa)
            g.draw(self.pc:getLienzo(), ox, oy, 0, s, s)
            if self.estado == 'dentro' and love.timer.getTime() - (self.desdeDentro or 0) < 4 then
                local texto = 'Esc · salir del ordenador'
                g.setFont(self.letraAviso)
                local tw = self.letraAviso:getWidth(texto) + 28
                g.setColor(0, 0, 0, 0.6)
                g.rectangle('fill', W - tw - 16, 16, tw, 40, 6)
                g.setColor(1, 1, 1, 0.9)
                g.print(texto, W - tw - 2, 22)
            end
        end
    else
        local k = self:getCerca()
        if k then
            local texto = 'Usar ordenador · ' .. self:ordenador(k).nombre
            local letra = self.letraAviso
            g.setFont(letra)
            local tw = 14 + 30 + 12 + letra:getWidth(texto) + 18
            local x, y = (W - tw) / 2, H - 110
            g.setColor(0, 0, 0, 0.7)
            g.rectangle('fill', x, y, tw, 46, 8, 8)
            g.setColor(1, 0.85, 0.3, 1)
            g.setLineWidth(2)
            g.rectangle('line', x + 14, y + 8, 30, 30, 4, 4)
            g.printf('E', x + 14, y + 23 - letra:getHeight() / 2, 30, 'center')
            g.setColor(1, 1, 1, 1)
            g.print(texto, x + 56, y + 23 - letra:getHeight() / 2)
        end
    end
    g.pop()
end

-- Entrada ----------------------------------------------------------------------

--- Una tecla. Devuelve true si la ha usado.
function TorreUsoPC:tecla(tecla)
    if self.estado == 'dentro' then
        if tecla == 'escape' then
            self:salir()
        else
            self.pc:tecla(tecla)
        end
        return true
    elseif self.estado then
        return true
    end
    if tecla == TorreUsoPC.teclaUsar then
        local k = self:getCerca()
        if k then
            self:entrar(k)
            return true
        end
    end
    return false
end

function TorreUsoPC:texto(t)
    if self.estado == 'dentro' then
        self.pc:texto(t)
        return true
    end
    return self.estado ~= nil
end

function TorreUsoPC:rueda(dy)
    if self.estado == 'dentro' then
        self.pc:rueda(dy)
        return true
    end
    return self.estado ~= nil
end

--- Ratón de la ventana (`accion` 'pulsar', 'soltar' o 'mover'). Devuelve
-- true si lo ha usado.
function TorreUsoPC:raton(accion, x, y, boton)
    if self.estado == 'dentro' then
        local s, ox, oy = encaje()
        local px = math.max(0, math.min(Ordenador.ancho - 1, (x - ox) / s))
        local py = math.max(0, math.min(Ordenador.alto - 1, (y - oy) / s))
        self.pc:raton(accion, px, py, boton)
        return true
    end
    return self.estado ~= nil
end

return TorreUsoPC
