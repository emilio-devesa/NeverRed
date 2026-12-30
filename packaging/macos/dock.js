// NeverRed — su icono en el Dock y sus ventanas (AppKit desde JavaScript for Automation,
// de serie en el sistema).
//
// El ejecutable de la app es un guion, y nada le decía a macOS que ya estaba abierta: el
// icono saltaba más de un minuto y su menú solo dejaba «Forzar salida» (U-94). Un lanzador
// nativo también lo resolvía (2.3.4), pero sin una firma de Apple macOS daba la app por
// dañada, y se quitó en la 2.3.8.
//
// Las ventanas las enseña este mismo programa porque es al único al que macOS da el nombre,
// el icono y el teclado de la app. Las que abría otro no existían para VoiceOver y no hacían
// caso a Intro ni a Escape (U-95).
//
// Uso: osascript -l JavaScript dock.js <dir-datos> <textos> <icono>
// Lo abre Launcher.sh, que lo cierra todo cuando se sale desde aquí. Por la entrada le llega
// qué ventana enseñar, y por la salida dice qué se ha elegido (ask_dock, en update-common.sh).
// NEVERRED_DIALOG_TIMEOUT_MS cierra las ventanas solas (para pruebas).
ObjC.import('Cocoa');

function readText(path) {
  var text = $.NSString.stringWithContentsOfFileEncodingError(path, $.NSUTF8StringEncoding, null);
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
  var texts = readTexts(argv[1]);
  // La barra de menús y VoiceOver toman de aquí el nombre: decían «osascript».
  $.NSBundle.mainBundle.infoDictionary.setObjectForKey($('NeverRed'), $('CFBundleName'));
  var app = $.NSApplication.sharedApplication;
  var modes = $([$.NSModalPanelRunLoopMode]);
  var testTimeout = parseInt(ObjC.unwrap($.NSProcessInfo.processInfo.environment
    .objectForKey('NEVERRED_DIALOG_TIMEOUT_MS')) || '0', 10) / 1000;

  // Enseña una ventana y devuelve qué botón se ha pulsado, contando desde 0, o -1 si se ha
  // cerrado sola.
  function show(alert, seconds) {
    var icon = $.NSImage.alloc.initWithContentsOfFile(argv[2] || '');
    if (!icon.isNil()) alert.icon = icon;
    alert.window.level = $.NSFloatingWindowLevel;
    alert.window.preventsApplicationTerminationWhenModal = false;  // «Salir» del Dock
    if (testTimeout || seconds) {
      app.performSelectorWithObjectAfterDelayInModes('abortModal', $(), testTimeout || seconds, modes);
    }
    app.activateIgnoringOtherApps(true);
    var answer = alert.runModal;
    $.NSObject.cancelPreviousPerformRequestsWithTarget(app);
    return answer - $.NSAlertFirstButtonReturn < 0 ? -1 : answer - $.NSAlertFirstButtonReturn;
  }

  // Versión nueva: qué trae, en un campo con desplazamiento, y que los datos se conservan.
  function update(remote, local, notes) {
    var alert = $.NSAlert.alloc.init;
    alert.messageText = texts.update_head.replace('{remote}', remote.replace(/^v/, ''))
      .replace('{local}', local);
    alert.informativeText = texts.update_safe + '\n\n' + texts.update_notes;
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
    view.string = notes || texts.update_fallback;
    view.selectedRange = $.NSMakeRange(0, 0);  // el campo se abre por donde esté el cursor
    view.delegate = delegate;
    alert.accessoryView = scroll;
    alert.window.title = texts.update_title;
    // macOS 27 desplaza el texto al abrirse la ventana: poco después se vuelve a la primera línea.
    view.performSelectorWithObjectAfterDelayInModes('scrollToBeginningOfDocument:', $(), 0.5, modes);
    return ['install', 'later', 'skip'][show(alert)] || 'later';
  }

  function notice(title, text, seconds) {
    var alert = $.NSAlert.alloc.init;
    alert.messageText = title;
    alert.informativeText = text;
    show(alert, parseInt(seconds, 10));
    return 'ok';
  }

  var input = $.NSFileHandle.fileHandleWithStandardInput;
  var output = $.NSFileHandle.fileHandleWithStandardOutput;
  var received = $.NSMutableData.data;

  ObjC.registerSubclass({
    name: 'NeverRedDock',
    // Sin declarar el protocolo NSApplicationDelegate: macOS 15 no lo encuentra y, en un Mac
    // con Intel, sus tipos no son estos.
    methods: {
      // Pulsar el icono, o abrir otra vez la app, lleva al navegador.
      'applicationShouldHandleReopen:hasVisibleWindows:': {
        types: ['bool', ['id', 'bool']],
        implementation: function () {
          var port = readText(argv[0] + '/server.port');
          if (port) $.NSWorkspace.sharedWorkspace.openURL($.NSURL.URLWithString('http://127.0.0.1:' + port));
          return false;
        }
      },
      // El teclado empieza en las novedades, que se recorren con las flechas. El campo se
      // quedaba también con Intro, que es «Instalar».
      'textView:doCommandBySelector:': {
        types: ['bool', ['id', 'selector']],
        implementation: function (view, command) {
          if (command !== 'insertNewline:') return false;
          view.window.defaultButtonCell.performClick(null);
          return true;
        }
      },
      // Una petición es una línea: sus campos acaban en \x1f y sus saltos de línea son \x1e.
      'received:': {
        types: ['void', ['id']],
        implementation: function (notification) {
          var data = notification.userInfo.objectForKey($.NSFileHandleNotificationDataItem);
          if (!Number(data.length)) return app.terminate(null);  // el lanzador ha terminado
          received.appendData(data);
          var text = $.NSString.alloc.initWithDataEncoding(received, $.NSUTF8StringEncoding);
          if (!text.isNil() && /\n$/.test(ObjC.unwrap(text))) {  // ha llegado entera
            received.setLength(0);
            ObjC.unwrap(text).trimEnd().split('\n').forEach(function (line) {
              var fields = line.replace(/\x1e/g, '\n').split('\x1f');
              var answer = '';  // si algo falla, enseña la de respaldo quien la pide
              try {
                answer = (fields[0] === 'update' ? update : notice).apply(null, fields.slice(1));
              } catch (error) {}
              output.writeData($(answer + '\n').dataUsingEncoding($.NSUTF8StringEncoding));
            });
          }
          input.readInBackgroundAndNotify;
        }
      }
    }
  });
  var delegate = $.NeverRedDock.alloc.init;  // la app no lo retiene
  app.delegate = delegate;
  app.setActivationPolicy($.NSApplicationActivationPolicyRegular);

  // Sin menú, Cmd+Q no haría nada.
  var bar = $.NSMenu.alloc.init, item = $.NSMenuItem.alloc.init, menu = $.NSMenu.alloc.init;
  menu.addItemWithTitleActionKeyEquivalent(texts.quit, 'terminate:', 'q');
  item.submenu = menu;
  bar.addItem(item);
  app.mainMenu = bar;

  $.NSNotificationCenter.defaultCenter.addObserverSelectorNameObject(delegate, 'received:',
    $.NSFileHandleReadCompletionNotification, input);
  input.readInBackgroundAndNotify;
  app.run;
}
