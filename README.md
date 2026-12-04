# PS2 Studio 0.4.0.dev0 — Play! experimental (NO publicar todavía)

**Esta rama es experimental.** No necesita PCSX2 ni lo integra: el motor de
emulación es **Play!**, compilado desde la revisión fijada en
[`tools/play-engine.lock.json`](tools/play-engine.lock.json). La versión
pública actual, alojada en `main`, continúa siendo el lanzador 0.3 con PCSX2.
No confundir la descarga pública `preview` con el motor experimental Play!.

## Funciones implementadas en la rama experimental

- Programa Windows con biblioteca, favoritos, búsqueda y carátulas PNG/GIF locales.
- Inicio de un juego ISO con `Play.exe --disc archivo.iso`.
- Inicio de homebrew PS2 ELF con `Play.exe --elf archivo.elf`.
- El ZIP interno comprobado incluye `engine/play/Play.exe` para el modo nativo.
  El lanzador también reconoce `engine/play-mesa/Play.exe` si se provee una
  variante de diagnóstico, pero esa carpeta no se incluye en el ZIP verificado.
  No usa instalaciones de PCSX2.
- Perfiles de resolución interna: auto/velocidad 1x, equilibrado 2x,
  calidad 4x, ultra 8x para OpenGL con GPU nativa.
- Mesa (renderizado software CPU) limitado a 1x, para no forzar escalado costoso.
- Vulkan compilado en la versión experimental, disponible solo con hardware
  adecuado, escala 1x y soporte verificado por Play! al arrancar.
- Solo ISO y ELF están habilitados para iniciar mediante la integración actual;
  otros formatos pueden aparecer en el listado, pero no se anuncian compatibles.
- Preferencias locales y sin descarga de BIOS/juegos/ROMs ni datos de usuario enviados.

## Lo que está probado y lo que NO

La [CI del 4 de diciembre](https://github.com/kiikoo1995-ops/ps2-studio-windows/actions/runs/47332755535)
confirmó un fotograma real de `cubes_demo.elf`, homebrew MIT de
[glampert/ps2-homebrew](https://github.com/glampert/ps2-homebrew), en Windows
virtual con Mesa llvmpipe 25.2.0 y OpenGL 1×. El ELF y el controlador Mesa
moderno de diagnóstico no están incluidos en el ZIP interno nativo.
Vulkan se compiló; no está verificado en ejecución en Windows.

El resultado no demuestra GPU nativa, ritmo de imagen, alta resolución,
sonido, mandos, estabilidad prolongada ni compatibilidad comercial. El
[registro de aceptación](docs/PLAY_RELEASE_ACCEPTANCE.md) incluye métricas,
hash del ZIP inspeccionado y las verificaciones que faltan.

## Ejecutar la integración experimental

La aplicación sola, ejecutada con `python app.py`, no incluye Play!
si no existe `engine/play/Play.exe` junto al ejecutable o a la raíz del
repositorio. La CI experimental prepara una distribución completa para pruebas
internas con las dos opciones de motor. No bajar ni ejecutar archivos de
juegos de origen dudoso; utiliza homebrew libre o tus propios archivos legítimos.

1. En GitHub → Actions abre «Experimental Play! engine build» en la rama
   `feature/play-engine`; el artefacto interno solo aparece si toda la CI pasa.
2. Descarga el ZIP experimental completo de esa ejecución (no el ZIP estable).
3. Extrae el directorio entero. No copies solo `PS2Studio.exe`.
4. Abre PS2 Studio, añade una carpeta de ISO/ELF, configura el modo de gráficos
   que soporte tu equipo y utiliza **Iniciar juego**.
5. Los controles, gráficos y audio dependen del motor Play! y del dispositivo.

## Pruebas locales

```powershell
python -m unittest discover -s tests -v
```

## Publicación, derechos y coste

Consulta [NOTICE.md](NOTICE.md) y el texto legal integrado
`engine/play/Play-LICENSE.txt`. Play! es un proyecto de terceros y la app no
está afiliada a Sony. La distribución del código frontal sigue siendo MIT.
No se incluyen ROMs, juegos, BIOS ni carátulas comerciales. Presupuesto: 0 €.

**Pendiente para publicación:** verificar desde el ZIP extraído el arranque en
Windows limpio sin PCSX2 y el renderizado sobre GPU nativa, medir ritmo de
imagen, comprobar controles y sonido, y cerrar la revisión de licencias.
No sustituir la versión `preview` con un artefacto interno.
