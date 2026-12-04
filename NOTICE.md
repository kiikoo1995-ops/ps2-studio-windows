# Avisos y licencias — rama experimental Play!

La versión **experimental** de PS2 Studio utiliza el motor de terceros
[Play!](https://github.com/jpd002/Play-), fijado al commit indicado en
`tools/play-engine.lock.json`. El motor no es un desarrollo original de PS2
Studio. La licencia del motor, incluida literalmente en el paquete bajo el
nombre `Play-LICENSE.txt`, permite redistribución con condiciones de
atribución, conservación del texto y descargo de responsabilidad.

El frontal PS2 Studio tiene licencia MIT. Sus términos no sustituyen los
términos del motor ni de sus dependencias. El ZIP interno auditado incluye Qt 5.15.2 y sus plugins, ANGLE, el
controlador software antiguo de Qt `opengl32sw.dll`, `D3Dcompiler_47.dll` y los
componentes empotrados en `PS2Studio.exe` por PyInstaller (incluidos Python,
Tcl/Tk y bibliotecas de terceros). El Mesa 25.2.0 utilizado exclusivamente en
la prueba diagnóstica no está en ese ZIP.

**Antes de publicar a usuarios finales** se necesita el inventario exacto,
los avisos y textos aplicables, y el cumplimiento de los términos de
redistribución (incluidos, según corresponda, fuente y sustitución/revinculado
de Qt). El único fichero externo de licencia dentro del ZIP es
`engine/play/Play-LICENSE.txt`; no cubre toda la cadena. Véase el
[inventario y la aceptación](docs/PLAY_RELEASE_ACCEPTANCE.md).

El código experimental no importa ni ejecuta PCSX2. La versión estable de
`main` sigue siendo, por separado, el lanzador PCSX2 0.3. El proyecto no
descarga ni distribuye juegos, firmware BIOS de Sony, claves, carátulas de
terceros ni archivos comerciales. Solo se deben utilizar homebrew libre o
imágenes obtenidas legalmente.

Las marcas PlayStation y PS2 pertenecen a sus titulares. Este proyecto no
está avalado por Sony, Play!, Qt, Mesa ni PCSX2. La edición independiente **no está autorizada para publicación**. El resultado
visual logrado en Windows virtual con OpenGL software valida únicamente aquel
experimento; aún no valida GPU nativa, Vulkan en ejecución ni rendimiento.
