// NeverRed — diálogo de actualización de macOS (AppKit desde JavaScript for
// Automation, de serie en el sistema).
//
// Sustituye al de Tkinter: el Tk 8.5 del Python de Apple, ya obsoleto, se
// cierra de golpe en macOS recientes y entonces solo quedaba el diálogo
// simple. Cuenta qué trae la versión, con las novedades en un campo con
// scroll, y tranquiliza: los datos se conservan y la descarga va firmada.
//
// Uso: osascript -l JavaScript update-dialog.js <remota> <fichero-notas> [local] [icono]
// Imprime: install | later | skip.
// NEVERRED_DIALOG_TIMEOUT_MS autocierra como 'later' (para pruebas).
ObjC.import('Cocoa');

var FALLBACK = 'Mejoras internas y correcciones de errores.\n\n' +
  'Tus datos y ajustes se conservan tal cual.';

function readNotes(path) {
  var data = $.NSData.dataWithContentsOfFile(path);
  if (data.isNil()) return '';
  var text = $.NSString.alloc.initWithDataEncoding(data, $.NSUTF8StringEncoding);
  // Bytes que no son UTF-8: se leen igualmente antes que perder las notas.
  if (text.isNil()) text = $.NSString.alloc.initWithDataEncoding(data, $.NSISOLatin1StringEncoding);
  return text.isNil() ? '' : ObjC.unwrap(text);
}

function run(argv) {
  var remote = (argv[0] || '').replace(/^v/, '');
  var local = argv[2] || '';
  var icon = argv[3] || '';
  var raw = readNotes(argv[1] || '').replace(/\r\n?/g, '\n');
  // Las notas pueden traer el bloque de descarga al final: en la app sobra
  // (el usuario ya la tiene instalada); nos quedamos con las novedades.
  var notes = raw.split('## Descargar')[0].trim().slice(0, 2000) || FALLBACK;
  var same = local && local.replace(/^v/, '') === remote.replace(/^v/, '');

  var app = $.NSApplication.sharedApplication;
  app.setActivationPolicy($.NSApplicationActivationPolicyAccessory);

  var alert = $.NSAlert.alloc.init;
  alert.messageText = 'NeverRed ' + remote + ' disponible' +
    (local && !same ? ' (tienes ' + local + ')' : '');
  alert.informativeText = 'Novedades de esta versión. Tus datos y ajustes se ' +
    'conservan. La descarga se verifica con firma antes de instalar.';
  if (icon) {
    var image = $.NSImage.alloc.initWithContentsOfFile(icon);
    if (!image.isNil()) alert.icon = image;
  }
  alert.addButtonWithTitle('Instalar');        // Intro
  alert.addButtonWithTitle('Más tarde');       // Escape
  alert.addButtonWithTitle('Omitir versión');
  alert.buttons.objectAtIndex(1).keyEquivalent = '\u001b';

  var scroll = $.NSTextView.scrollableTextView;
  scroll.frame = $.NSMakeRect(0, 0, 460, 200);
  scroll.borderType = $.NSBezelBorder;
  var view = scroll.documentView;
  view.editable = false;
  view.selectable = true;
  view.font = $.NSFont.systemFontOfSize(12);
  view.string = notes;
  alert.accessoryView = scroll;
  alert.window.title = 'Actualización de NeverRed';

  var timeout = parseInt(ObjC.unwrap($.NSProcessInfo.processInfo.environment
    .objectForKey('NEVERRED_DIALOG_TIMEOUT_MS')) || '0', 10);
  if (timeout > 0) {
    app.performSelectorWithObjectAfterDelayInModes('abortModal', $(), timeout / 1000,
      $([$.NSModalPanelRunLoopMode, $.NSDefaultRunLoopMode]));
  }
  app.activateIgnoringOtherApps(true);
  alert.window.level = $.NSFloatingWindowLevel;
  // Al colocarse en la ventana el campo baja unas líneas: se lleva al
  // principio una vez abierto, para que las novedades se lean desde arriba.
  view.performSelectorWithObjectAfterDelayInModes('scrollToBeginningOfDocument:', $(), 0,
    $([$.NSModalPanelRunLoopMode]));
  var answer = alert.runModal;
  if (answer === $.NSAlertFirstButtonReturn) return 'install';
  if (answer === $.NSAlertThirdButtonReturn) return 'skip';
  return 'later';
}
