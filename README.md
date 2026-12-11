# Soporte TI (portable)

Herramienta de escritorio para Windows 10/11: ficha tecnica del equipo, drivers pendientes,
actualizacion de programas con `winget upgrade` y drivers desde la herramienta oficial del fabricante.

## Uso portable (sin instalar)
1. En un PC con Python 3.10+ ejecuta `build_exe.bat` una sola vez. Genera `dist\SoporteTI.exe`.
2. Copia `SoporteTI.exe` a un pendrive. En cualquier equipo: doble clic y acepta el aviso de administrador.
3. No instala nada ni toca el registro. Lo unico que escribe son archivos temporales (`%TEMP%\SoporteTI_HPIA`) y los informes que tu exportes.

Sin compilar: `Iniciar_SoporteTI.bat` (requiere Python en el equipo).

## Requisitos en el equipo objetivo
- Administrador (para instalar drivers y actualizar programas). Sin admin solo consulta.
- Internet para Windows Update y winget. winget viene con "App Installer" (Windows 10 1809+ / 11).

## Pruebas
`python test_backend.py` (parsers de winget, ficha tecnica, deteccion de fabricante; corre en cualquier SO).

## Notas
- Dell y HP: busqueda y aplicacion automatica via Dell Command | Update (`dcu-cli`) y HP Image Assistant.
- Lenovo y Acer: modo guiado (instala/abre la herramienta o la pagina oficial con el serial).
- El `.exe` no esta firmado: algunos antivirus/EDR hospitalarios pueden bloquearlo; pide a TI que lo autorice.

## Integración con Bitácora TI

En la pestaña **Equipo**:
- **Enviar a Bitácora TI**: envía la ficha al servidor (pide servidor, token, N° de activo, área, ubicación). Servidor y token se recuerdan en `bitacora_ti.json` junto al ejecutable.
- **Exportar ficha (.json)**: guarda la ficha para importarla en la web cuando el equipo no tiene red.
