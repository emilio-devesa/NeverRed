// NeverRed — su icono en el Dock (AppKit desde JavaScript for Automation, de serie
// en el sistema).
//
// El ejecutable de la app es un guion, y nada le decía a macOS que ya estaba abierta:
// el icono saltaba más de un minuto y su menú solo dejaba «Forzar salida» (U-94). Un
// lanzador nativo también lo resuelve, pero sin una firma de Apple macOS lo da por
// dañado (2.3.4 a 2.3.8).
//
// Uso: osascript -l JavaScript dock.js <dirección> <pid del servidor> <textos>
// Lo abre y lo cierra Launcher.sh. Salir de aquí detiene el servidor.
ObjC.import('Cocoa');
ObjC.bindFunction('kill', ['int', ['int', 'int']]);

function run(argv) {
  var server = parseInt(argv[1], 10);
  var texts = ObjC.unwrap($.NSString.stringWithContentsOfFileEncodingError(argv[2], $.NSUTF8StringEncoding, null)) || '';

  ObjC.registerSubclass({
    name: 'NeverRedDock',
    protocols: ['NSApplicationDelegate'],
    methods: {
      // Pulsar el icono, o abrir otra vez la app, lleva al navegador.
      'applicationShouldHandleReopen:hasVisibleWindows:': {
        types: ['bool', ['id', 'bool']],
        implementation: function () {
          $.NSWorkspace.sharedWorkspace.openURL($.NSURL.URLWithString(argv[0]));
          return false;
        }
      },
      'applicationWillTerminate:': {
        types: ['void', ['id']],
        implementation: function () { $.kill(server, 15); }
      }
    }
  });
  var app = $.NSApplication.sharedApplication;
  var delegate = $.NeverRedDock.alloc.init;  // la app no lo retiene
  app.delegate = delegate;
  app.setActivationPolicy($.NSApplicationActivationPolicyRegular);

  // Sin menú, Cmd+Q no haría nada.
  var bar = $.NSMenu.alloc.init, item = $.NSMenuItem.alloc.init, menu = $.NSMenu.alloc.init;
  menu.addItemWithTitleActionKeyEquivalent((/^quit=(.*)$/m.exec(texts) || ['', 'NeverRed'])[1], 'terminate:', 'q');
  item.submenu = menu;
  bar.addItem(item);
  app.mainMenu = bar;
  app.run;
}
