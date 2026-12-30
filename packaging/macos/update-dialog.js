// NeverRed — diálogo de actualización de macOS (AppKit desde JavaScript for
// Automation, de serie en el sistema).
//
// Sustituye al de Tkinter: el Tk 8.5 del Python de Apple, ya obsoleto, se
// cierra de golpe en macOS recientes y entonces solo quedaba el diálogo
// simple. Cuenta qué trae la versión, con las novedades en un campo con
// scroll, y tranquiliza: los datos se conservan y la descarga va firmada.
//
// Uso: osascript -l JavaScript update-dialog.js <remota> <fichero-notas> <local> <icono> <textos>
// <textos> es i18n/<idioma>.txt: los elige y los pasa check-update.sh (U-51).
// Imprime: install | later | skip.
// NEVERRED_DIALOG_TIMEOUT_MS autocierra como 'later' (para pruebas).
ObjC.import('Cocoa');

function readText(path) {
  var data = $.NSData.dataWithContentsOfFile(path);
  if (data.isNil()) return '';
  var text = $.NSString.alloc.initWithDataEncoding(data, $.NSUTF8StringEncoding);
  // Bytes que no son UTF-8: se leen igualmente antes que perder las notas.
  if (text.isNil()) text = $.NSString.alloc.initWithDataEncoding(data, $.NSISOLatin1StringEncoding);
  return text.isNil() ? '' : ObjC.unwrap(text);
}

// Líneas `clave=texto`; `\n` es un salto de línea.
function readTexts(path) {
  var texts = {};
  readText(path).split('\n').forEach(function (line) {
    var at = line.indexOf('=');
    if (at > 0) texts[line.slice(0, at)] = line.slice(at + 1).replace(/\\n/g, '\n');
  });
  return texts;
}

function run(argv) {
  var remote = (argv[0] || '').replace(/^v/, '');
  var local = argv[2] || '';
  var icon = argv[3] || '';
  var texts = readTexts(argv[4] || '');
  var raw = readText(argv[1] || '').replace(/\r\n?/g, '\n');
  // Las notas pueden traer el bloque de descarga al final: en la app sobra
  // (el usuario ya la tiene instalada); nos quedamos con las novedades.
  var notes = raw.split('## Descargar')[0].trim().slice(0, 2000) || texts.update_fallback;

  var app = $.NSApplication.sharedApplication;
  app.setActivationPolicy($.NSApplicationActivationPolicyAccessory);

  var alert = $.NSAlert.alloc.init;
  alert.messageText = texts.update_head.replace('{remote}', remote)
    .replace('{local}', local.replace(/^v/, ''));
  alert.informativeText = texts.update_safe + '\n\n' + texts.update_notes;
  if (icon) {
    var image = $.NSImage.alloc.initWithContentsOfFile(icon);
    if (!image.isNil()) alert.icon = image;
  }
  alert.addButtonWithTitle(texts.install);  // Intro
  alert.addButtonWithTitle(texts.later);    // Escape
  alert.addButtonWithTitle(texts.skip);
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
  alert.window.title = texts.update_title;

  var timeout = parseInt(ObjC.unwrap($.NSProcessInfo.processInfo.environment
    .objectForKey('NEVERRED_DIALOG_TIMEOUT_MS')) || '0', 10);
  if (timeout > 0) {
    app.performSelectorWithObjectAfterDelayInModes('abortModal', $(), timeout / 1000,
      $([$.NSModalPanelRunLoopMode, $.NSDefaultRunLoopMode]));
  }
  app.finishLaunching;  // sin esto, para VoiceOver no hay ninguna ventana (U-95)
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
