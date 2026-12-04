# Aceptación de la edición Windows independiente

Estado: **prueba interna de Play!, no publicación aprobada.** La descarga pública `preview` pertenece al lanzador antiguo; no sustituirla con este ZIP.

## Evidencia reproducible

- [Compilación experimental 47332755535](https://github.com/kiikoo1995-ops/ps2-studio-windows/actions/runs/47332755535), commit `d4f5cbfeca176572a15094d398cac707aeb972e4`, Windows Server 2022 x64 virtual, Qt 5.15.2, CPython 3.12.10, PyInstaller 6.22.3.
- [Diagnóstico Windows](https://github.com/kiikoo1995-ops/ps2-studio-windows/actions/runs/47332755535/artifacts/15840076309): Cubes Demo (homebrew MIT) produjo un fotograma real de 970 × 589, con 3387 de 4050 muestras iluminadas y 157 colores. OpenGL software Mesa llvmpipe 25.2.0, escala interna 1×. El contador de la máquina virtual emulada promedió 58,0 FPS en 34 muestras; **no** es una medida de ritmo de fotogramas, GPU nativa, alta resolución, fluidez de juegos, sonido o mandos. El control visual Linux y 45 pruebas unitarias también pasaron. Vulkan se compiló; no se verificó su renderizado en Windows.
- [Artefacto interno](https://github.com/kiikoo1995-ops/ps2-studio-windows/actions/runs/47332755535/artifacts/15841515894): dentro del archivo de Actions, el ZIP que se valida es `PS2Studio-Play-internal.zip`. SHA-256 calculado de sus bytes, coincidente con CI: `98509891751613f52bc57188c79c585fc52550d3847d5dbff5d9d10ec3a9e04c`. El ZIP contiene 24 ficheros, incluido `PS2Studio.exe` y `engine/play/Play.exe` x64. No se encontraron binarios PCSX2, BIOS, medios de juegos ni ELF dentro de ese ZIP. Esto es comprobación de contenido, no arranque del paquete nativo extraído.
- El ZIP no contiene `engine/play-mesa` ni los dos binarios app-local `opengl32.dll` y `libgallium_wgl.dll` usados para el diagnóstico moderno. Sí contiene el `opengl32sw.dll` antiguo de Qt. No extrapolar al ZIP ni a ese fallback el resultado con Mesa 25.2.0.

## Inventario y bloqueos de redistribución

| Componentes localizados | Qué falta antes de publicar |
|---|---|
| `PS2Studio.exe`, bootloader PyInstaller y código frontal | Incluir MIT del frontal en el ZIP y registrar la versión y los términos aplicables del bootloader. |
| CPython 3.12.10, Tcl/Tk, OpenSSL, zlib, módulos binarios y runtimes MSVC/UCRT en el ejecutable autoextraíble | Generar inventario recursivo del CArchive/PYZ, identificar versión y origen por fichero, incluir licencia de Python y los avisos de terceros que correspondan; verificar redistribución de runtimes Microsoft. |
| `engine/play/Play.exe`, y `Play-LICENSE.txt` incluido | Inventariar también las bibliotecas incorporadas estáticamente de cada submódulo y las dependencias nativas importadas. La atribución Play! no cubre toda la cadena. |
| `Qt5Core`, `Qt5Gui`, `Qt5Svg`, `Qt5Widgets` y plugins de plataforma/iconos/imágenes/estilo | Registrar módulos y versiones exactos y sus terceros (incluidos codecs de imagen); incluir textos aplicables y entregar el fuente correspondiente y la posibilidad de sustituir/revincular Qt conforme a los términos aplicables. |
| `libEGL.dll`, `libGLESv2.dll`, `opengl32sw.dll`, `D3Dcompiler_47.dll` externos | Identificar versiones/origen y avisos exactos de ANGLE, Mesa/LLVM y Microsoft, o retirarlos si el candidato supera las pruebas sin ellos. No incorporar el Mesa moderno de diagnóstico sin su propia revisión. |

El único fichero de licencia externo dentro del ZIP inspeccionado es `Play-LICENSE.txt`. El contenedor del frontal tiene 995 entradas: eso no equivale a 995 dependencias. El inventario debe cubrir también dependencias empotradas y archivos sin extensión de licencia. Referencias de origen: [licencias de Qt](https://doc.qt.io/qt-6/licensing.html) (confirmar las de cada módulo exacto de Qt 5.15.2), [PyInstaller](https://pyinstaller.org/en/stable/license.html), [licencia de Python 3.12](https://docs.python.org/3.12/license.html), [redistribución de runtimes de Microsoft](https://learn.microsoft.com/cpp/windows/redistributing-visual-cpp-files) y [DirectX SDK](https://learn.microsoft.com/en-us/windows/desktop/directx-sdk--august-2009-).


### Comprobación automática

```powershell
python tools/audit_play_package.py PS2Studio-Play-internal.zip --inventory-only --expected-qt 5.15.2.0 --expected-python 312
python tools/audit_play_package.py PS2Studio-Play-candidate.zip --qt-root `$env:QT_ROOT_DIR --expected-qt 5.15.2.0 --expected-python 312
```

La primera orden no extrae ni ejecuta contenido. Para el candidato, omite `--inventory-only`: la revisión falla si faltan el MIT raíz, `NOTICE.md` o `licenses/THIRD_PARTY.json`, si un binario carece de atribución, o si un aviso declarado no se incluye. `--qt-root` compara por SHA-256 cada DLL de Qt y cada plugin conservado contra `bin`/`plugins` del SDK instalado. No basta con pasar la comprobación: la revisión humana cubre licencias empotradas, exactitud de fuente y pruebas de arranque. Véase [índice de textos ya preparados](../licenses/README.md).

## Puertas de aceptación para el candidato final

1. **Archivo**: generar ZIP x64, manifiesto de ruta/versiones/origen/SHA-256 (incluidos binarios empotrados), licencias y SHA-256 del propio ZIP. Verificarlo tras descargarlo, no solo en el directorio de compilación. No incluir ROM, BIOS de Sony, juegos, claves ni carátulas ajenas. Publicar solo tras revisar el manifiesto sin componentes de origen o derechos indefinidos.
2. **Arranque autónomo**: en Windows x64 limpio sin PCSX2, Python, Qt ni Play! instalados, sin red y con perfil nuevo, extraer el ZIP entero a una ruta con espacios y caracteres españoles. Abrir `PS2Studio.exe`, añadir una carpeta con un ELF homebrew legal, seleccionarlo y pulsar **Iniciar**. Verificar que se ejecuta exactamente el `Play.exe` extraído, que no se consulta ni ejecuta PCSX2 y que el escritorio de la aplicación funciona. Probar además mensaje de motor ausente retirándolo solo en una copia de pruebas.
3. **Imagen y rendimiento**: desde ese mismo ZIP, verificar con GPU física una escena no negra. Registrar GPU, controlador, versión de Windows, modo, tamaño interno/ventana, duración, muestras, ritmo de imagen (mediana/p95/p99 del tiempo de fotograma), FPS y errores. Medir OpenGL 1×/2×/4×/8× por separado; no extrapolar. Probar Vulkan como caso separado en un equipo compatible; si no está validado, indicarlo o mantenerlo experimental. No contar la prueba del controlador software como representante de la GPU del usuario.
4. **Control y estabilidad**: confirmar sonido y mando en una prueba identificada, biblioteca/favoritos/caratulas, cierre y relanzamiento, y sesiones prolongadas de software legal. La tabla de compatibilidad debe indicar versión, hardware, software probado y resultado; no publicar afirmaciones sobre juegos comerciales a partir de una demo.
5. **Publicación**: enlazar solo un candidato que supere lo anterior. Mantener el ZIP experimental y la publicación pública antigua claramente separados hasta decidir la promoción.
