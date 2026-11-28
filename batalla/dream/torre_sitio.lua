--- La torre del asentamiento en la escena 3D del sitio: el rascacielos de
-- tools/blender/torre_3d.py (el mismo que el mapa dibuja de lejos,
-- tools/blender/hito_mapa.py), con el pie en la plaza del centro del plano
-- (Plano:asentamiento, `plano.torre`) y la corona del color de la nación.
--
--   local torre = TorreSitio.nueva(dream, conversor, plano, color)
--   torre:dibujar()

local TorreSitio = {}
TorreSitio.__index = TorreSitio

TorreSitio.modelo = 'assets/batalla/torre/torre'

--- La torre del `plano` (nil si el plano no tiene plaza de torre o falta el
-- modelo). `color`: el de la nación dueña, para la corona.
function TorreSitio.nueva(dream, conversor, plano, color)
    if not (plano and plano.torre) or not love.filesystem.getInfo(TorreSitio.modelo .. '.glb', 'file') then
        return nil
    end
    local self = setmetatable({}, TorreSitio)
    self.objeto = dream:loadObject(TorreSitio.modelo, { decodeBlenderNames = false })
    local t = plano.torre
    local x, y, z = conversor:punto(t[1], t[2], t[3])
    self.objeto:resetTransform()
    self.objeto:translate(x, y, z)
    -- El modelo va en metros y la escena en unidades de 10 m
    -- (batalla/dream/conversor.lua: 100 px por unidad).
    local m = require('batalla.dream.conversor').escala * 10
    self.objeto:scale(m, m, m)
    local corona = self.objeto.objects.torreCorona
    if corona and color then
        for _, malla in ipairs(corona.meshes or {}) do
            local material = malla:getMaterial()
            if material and material.setColor then
                material:setColor(color[1], color[2], color[3], 1)
            end
        end
    end
    print(string.format('TORRE en %.0f,%.0f (z %.1f m)', t[1], t[2], t[3] / 10))
    return self
end

function TorreSitio:dibujar()
    love.graphics.setColor(1, 1, 1, 1)
    require('lib.3DreamEngine'):draw(self.objeto)
end

return TorreSitio
