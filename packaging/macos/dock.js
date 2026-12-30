// NeverRed — su icono en el Dock (AppKit desde JavaScript for Automation, de serie
// en el sistema).
//
// El ejecutable de la app es un guion, y nada le decía a macOS que ya estaba abierta:
// el icono saltaba más de un minuto y su menú solo dejaba «Forzar salida» (U-94). Un
// lanzador nativo también lo resuelve, pero sin una firma de Apple macOS lo da por
// dañado (2.3.4 a 2.3.8).
//
// Uso: osascript -l JavaScript dock.js <dir-datos> <textos>
// Lo abre Launcher.sh, que lo cierra todo cuando se sale desde aquí.
ObjC.import('Cocoa');

function readText(path) {
  var text = $.NSString.stringWithContentsOfFileEncodingError(path, $.NSUTF8StringEncoding, null);
  return text.isNil() ? '' : ObjC.unwrap(text);
}

function run(argv) {
  ObjC.registerSubclass({
    name: 'NeverRedDock',
    protocols: ['NSApplicationDelegate'],
    methods: {
      // Pulsar el icono, o abrir otra vez la app, lleva al navegador.
      'applicationShouldHandleReopen:hasVisibleWindows:': {
        types: ['bool', ['id', 'bool']],
        implementation: function () {
          var port = readText(argv[0] + '/server.port');
          if (port) $.NSWorkspace.sharedWorkspace.openURL($.NSURL.URLWithString('http://127.0.0.1:' + port));
          return false;
        }
      }
    }
  });
  var app = $.NSApplication.sharedApplication;
  var delegate = $.NeverRedDock.alloc.init;  // la app no lo retiene
  app.delegate = delegate;
  app.setActivationPolicy($.NSApplicationActivationPolicyRegular);

  // Sin menú, Cmd+Q no haría nada.
  var bar = $.NSMenu.alloc.init, item = $.NSMenuItem.alloc.init, menu = $.NSMenu.alloc.init;
  menu.addItemWithTitleActionKeyEquivalent((/^quit=(.*)$/m.exec(readText(argv[1])) || ['', 'NeverRed'])[1], 'terminate:', 'q');
  item.submenu = menu;
  bar.addItem(item);
  app.mainMenu = bar;
  app.run;
}
