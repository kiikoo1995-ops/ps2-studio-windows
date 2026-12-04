# Candidato independiente de PS2 Studio para Windows x64

El código de este paso de preparación no publica ni cambia la descarga anterior. El ZIP de referencia es el artefacto interno `15842043269` del commit `5863685bfa942561f7de3541c3a6de19b695a03a`. El ZIP interno tiene SHA-256 `b3879082ac652c06fb755fce07617820c22eb510c1f2779a6ae0f34ced0a35b6`.

## Comprobado

- **Windows con GPU física:** la misma descarga interna, comprobada por SHA-256 y extraída sin añadir Mesa ni modificar binarios, arrancó el Play! incluido y dibujó la demo libre Cubes con OpenGL 1× en una NVIDIA RTX 3060. Se registró una captura de 970 × 589 (SHA-256 `34981bcdbE2348971fa1102871f90d77cf652e50390bb4a9af9081c8e8676061`). No se ha comprobado Vulkan en ejecución ni se infiere compatibilidad comercial.
- [Compilación y pruebas Windows/Linux](https://github.com/kiikoo1995-ops/ps2-studio-windows/actions/runs/47335891875): 48 pruebas unitarias, dos demos legales con imagen en Windows mediante Mesa sólo para el laboratorio, y Cubes iniciada desde el frontend extraído con la copia de Play! incluida.
- El motor cargó sus cuatro bibliotecas VC++ x64 app-local. Las huellas de las cuatro DLL firmadas corresponden al inventario del paquete. Sin PCSX2, BIOS, juegos, los DLL de Mesa de laboratorio, ANGLE ni símbolos de depuración en el ZIP.
- Se cotejaron 16 DLL/plugins de Qt byte a byte con el SDK oficial Qt 5.15.2 para MSVC 2019 x64. Los tres archivos de código fuente oficiales coincidieron con [sus huellas fijadas](../licenses/qt-corresponding-source-5.15.2.json). Esto no significa que se haya validado una compilación alternativa de Qt ni la difusión de esos archivos junto a una descarga.
- [Interfaz](https://github.com/kiikoo1995-ops/ps2-studio-windows/actions/runs/47335891826): probado el comportamiento y los controles en ventana pequeña. [Compilación Windows del frontend](https://github.com/kiikoo1995-ops/ps2-studio-windows/actions/runs/47335893557): correcta.

## Antes de ofrecer una descarga

1. Arranque y renderizado nativo OpenGL 1× comprobados como se describe arriba. Mantener las limitaciones de Vulkan y de escalas superiores hasta contar con pruebas propias.
2. Cerrar el [manifiesto exacto de avisos y fuentes](PLAY_NOTICE_STAGING.md) y publicar un ZIP versionado junto a su hash. El inventario estructural no certifica por sí solo la redistribución.
3. Tras comprobar el acceso público al ZIP, identificar el enlace en la web como la edición con Play! y conservar la descarga anterior como referencia separada. No sobrescribir la release `preview`.
