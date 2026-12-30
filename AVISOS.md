# Avisos de licencia

## NeverRed

    Copyright (C) 2026 Emilio Devesa

    NeverRed is free software: you can redistribute it and/or modify
    it under the terms of the GNU General Public License as published by
    the Free Software Foundation, either version 3 of the License, or
    (at your option) any later version.

    NeverRed is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
    GNU General Public License for more details.

    You should have received a copy of the GNU General Public License
    along with NeverRed.  If not, see <https://www.gnu.org/licenses/>.

En resumen: puedes usarlo, copiarlo y cambiarlo. Si repartes una versión tuya, con cambios o
sin ellos, quien la reciba tiene que tener el código y los mismos permisos. No hay garantía.
Vale el texto en inglés, que está entero en [`LICENSE`](LICENSE).

Es la licencia de todos los archivos de NeverRed, salvo los de otros que se nombran abajo.

### Permiso adicional para Windows

Los programas de Windows llevan dentro bibliotecas de Microsoft que Python necesita y que no
son libres. Este permiso deja repartirlos así:

    Additional permission under GNU GPL version 3 section 7

    If you modify this Program, or any covered work, by linking or combining
    it with the Microsoft Visual C++ Runtime or the Microsoft Universal C
    Runtime (or a modified version of those libraries), containing parts
    covered by the terms of the Microsoft Software License Terms, the
    licensors of this Program grant you additional permission to convey the
    resulting work.

## De otros, en el código

| Qué | Dónde | Licencia |
|---|---|---|
| El icono del sol del botón de tema, de [Lucide](https://lucide.dev) | `index.html`, `privacidad.html`, `condiciones.html` | ISC |
| Parte del cálculo de los códigos QR, de la [biblioteca de Project Nayuki](https://www.nayuki.io/page/qr-code-generator-library) | `js/ui/qr.mjs` | MIT |
| Los certificados raíz de Mozilla, en la [versión que prepara curl](https://curl.se/docs/caextract.html) | `packaging/windows/cacert.pem` y el paquete de Windows | [MPL 2.0](https://mozilla.org/MPL/2.0/) |

### Lucide

    ISC License

    Copyright (c) 2026 Lucide Icons and Contributors

    Permission to use, copy, modify, and/or distribute this software for any
    purpose with or without fee is hereby granted, provided that the above
    copyright notice and this permission notice appear in all copies.

    THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
    WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
    MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
    ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
    WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
    ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
    OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

### QR Code generator library

    Copyright (c) Project Nayuki. (MIT License)
    https://www.nayuki.io/page/qr-code-generator-library

    Permission is hereby granted, free of charge, to any person obtaining a copy of
    this software and associated documentation files (the "Software"), to deal in
    the Software without restriction, including without limitation the rights to
    use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of
    the Software, and to permit persons to whom the Software is furnished to do so,
    subject to the following conditions:
    - The above copyright notice and this permission notice shall be included in
      all copies or substantial portions of the Software.
    - The Software is provided "as is", without warranty of any kind, express or
      implied, including but not limited to the warranties of merchantability,
      fitness for a particular purpose and noninfringement. In no event shall the
      authors or copyright holders be liable for any claim, damages or other
      liability, whether in an action of contract, tort or otherwise, arising from,
      out of or in connection with the Software or the use or other dealings in the
      Software.

## De otros, en los paquetes

- **Windows, instalador y `NeverRed-windows-<versión>.zip`:** `NeverRed.exe` y
  `NeverRed-Update.exe` llevan dentro [Python](https://www.python.org) y las bibliotecas que
  usa, entre ellas OpenSSL, SQLite, libffi, bzip2 y Tcl/Tk. Sus licencias están en
  `LICENSE-Python.txt`, en la carpeta del programa. Se construyen con
  [PyInstaller](https://pyinstaller.org) (GPL 2.0 o posterior, con una excepción para los
  programas que crea) y el instalador, con [Inno Setup](https://jrsoftware.org/isinfo.php).
- **Linux, AppImage:** empieza con el
  [arranque de AppImage](https://github.com/AppImage/type2-runtime) (MIT), que lleva dentro
  [libfuse](https://github.com/libfuse/libfuse) (LGPL 2.1),
  [squashfuse](https://github.com/vasi/squashfuse) (BSD),
  [Zstandard](https://github.com/facebook/zstd) (BSD), [zlib](https://zlib.net) (zlib) y
  [musl](https://musl.libc.org) (MIT). El código de todo ello está en esos enlaces.
- **Docker:** la imagen parte de la [oficial de Python](https://hub.docker.com/_/python),
  sobre Debian. Las licencias de lo que trae están en `/usr/share/doc/*/copyright` y en
  `/usr/local/lib/python3.12/LICENSE.txt`.
- **macOS y el ZIP portable de Windows** no llevan programas de otros: usan el Python del
  equipo.
