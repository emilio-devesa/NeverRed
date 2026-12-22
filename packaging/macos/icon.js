// NeverRed — iconset de macOS a partir de icon.svg (AppKit desde JavaScript
// for Automation, de serie en el sistema).
//
// Antes salía de una miniatura de QuickLook, que pinta sobre blanco: el
// icono tenía esquinas blancas y ocupaba todo el lienzo. Aquí cada tamaño se
// dibuja desde el vector, con fondo transparente, en la retícula de los
// iconos de macOS (el cuerpo ocupa 824 de 1024 px, centrado) y con una
// sombra suave debajo.
//
// Uso: osascript -l JavaScript icon.js <icon.svg> <dir.iconset> [16,32,... [windows|opaque|maskable]]
// Con la lista de tamaños escribe <dir>/<lado>.png de cada uno; con
// «windows», al estilo de esa plataforma: casi sin margen (1 px a 16-32 px,
// un 3 % por lado en los grandes, en píxeles enteros) y sin sombra. Así sale
// el icono de Windows (packaging/windows/make_icon.py).
// Con «opaque» o «maskable», para la PWA (packaging/make_pwa_icons.py): fondo
// del icono en todo el lienzo, sin transparencia ni sombra. «opaque» llena el
// lienzo (iOS redondea las esquinas por su cuenta); «maskable» deja el dibujo
// dentro de la zona segura (círculo del 80 %) que Android recorta.
ObjC.import('Cocoa');

// Tamaños de un .iconset: nombre del fichero y lado en píxeles.
var SIZES = [
  ['icon_16x16.png', 16], ['icon_16x16@2x.png', 32],
  ['icon_32x32.png', 32], ['icon_32x32@2x.png', 64],
  ['icon_128x128.png', 128], ['icon_128x128@2x.png', 256],
  ['icon_256x256.png', 256], ['icon_256x256@2x.png', 512],
  ['icon_512x512.png', 512], ['icon_512x512@2x.png', 1024]
];
var BODY = 824 / 1024;   // retícula de Apple
var DRAWN = 60 / 64;     // en icon.svg el cuadrado va de 2 a 62 de 64
var MASKABLE = 0.56;     // lado del cuadrado dentro del círculo del 80 % (0,8/√2)

function render(svg, side, path, style) {
  var windows = style === 'windows', pwa = style === 'opaque' || style === 'maskable';
  var rep = $.NSBitmapImageRep.alloc
    .initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(
      null, side, side, 8, 4, true, false, $.NSDeviceRGBColorSpace, 0, 0);
  rep.size = $.NSMakeSize(side, side);
  var ctx = $.NSGraphicsContext.graphicsContextWithBitmapImageRep(rep);
  $.NSGraphicsContext.saveGraphicsState;
  $.NSGraphicsContext.setCurrentContext(ctx);
  ctx.imageInterpolation = $.NSImageInterpolationHigh;
  if (pwa) {  // el mismo fondo que el cuadrado de icon.svg (#10141b)
    $.NSColor.colorWithDeviceRedGreenBlueAlpha(0x10 / 255, 0x14 / 255, 0x1b / 255, 1).setFill;
    $.NSRectFill($.NSMakeRect(0, 0, side, side));
  }
  if (!windows && !pwa && side >= 64) {  // en los pequeños la sombra solo emborrona
    var shadow = $.NSShadow.alloc.init;
    shadow.shadowOffset = $.NSMakeSize(0, -side * 10 / 1024);
    shadow.shadowBlurRadius = side * 20 / 1024;
    shadow.shadowColor = $.NSColor.colorWithCalibratedWhiteAlpha(0, 0.3);
    shadow.set;
  }
  var body = style === 'opaque' ? side
    : style === 'maskable' ? side * MASKABLE
    : windows ? side - 2 * Math.max(1, Math.round(side / 32)) : side * BODY;
  var full = body / DRAWN;
  var origin = (side - full) / 2;
  svg.drawInRectFromRectOperationFraction($.NSMakeRect(origin, origin, full, full),
    $.NSZeroRect, $.NSCompositingOperationSourceOver, 1);
  ctx.flushGraphics;
  $.NSGraphicsContext.restoreGraphicsState;
  var png = rep.representationUsingTypeProperties($.NSBitmapImageFileTypePNG, $());
  if (png.isNil() || !png.writeToFileAtomically(path, true)) throw new Error('no se pudo escribir ' + path);
}

function run(argv) {
  var svg = $.NSImage.alloc.initWithContentsOfFile(argv[0]);
  if (svg.isNil()) throw new Error('no se pudo leer ' + argv[0]);
  $.NSFileManager.defaultManager
    .createDirectoryAtPathWithIntermediateDirectoriesAttributesError(argv[1], true, $(), null);
  var sizes = argv[2] ? argv[2].split(',').map(function (n) {
    return [parseInt(n, 10) + '.png', parseInt(n, 10)];
  }) : SIZES;
  sizes.forEach(function (s) { render(svg, s[1], argv[1] + '/' + s[0], argv[3] || ''); });
  return sizes.length + ' tamaños';
}
