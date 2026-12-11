# soporteti

Agente portable para Windows 10/11: ficha técnica del equipo, drivers pendientes (Windows Update
y dispositivos con problema), actualización de programas con `winget` y herramientas oficiales del
fabricante (Dell/HP automático; Lenovo/Acer/ASUS guiado). Integrado con **Bitácora TI** para
enviar la ficha por red (token) o exportarla a `.json` cuando no hay red.

## Stack

- Python 3.10+ (solo librería estándar) + `tkinter`
- PowerShell/CIM, COM de Windows Update, `winget`
- Windows 10/11 como objetivo (no corre en Linux/macOS)

## Comandos

```bash
python test_backend.py                        # tests de lógica pura (cualquier SO)
python -m py_compile backend.py app.py        # sintaxis
python app.py                                 # GUI (mejor como administrador)
build_exe.bat                                 # PyInstaller -> dist\SoporteTI.exe
```

## Estructura

- `backend.py` — CIM/PowerShell (sysinfo), Windows Update COM (drivers), `winget`, OEM,
  integración Bitácora (`send_to_bitacora`, config en `bitacora_ti.json`)
- `app.py` — GUI Tkinter: pestañas Equipo / Drivers / Programas / Fabricante
- `test_backend.py` — pruebas unitarias de parsers y reglas puras
- `README.md` — uso portable, requisitos e integración con Bitácora TI
- `build_exe.bat`, `Iniciar_SoporteTI.bat` — empaquetado y arranque sin compilar

## Grafo

```bash
bash /mnt/datos/scripts/grafo.sh .   # construye/actualiza graphify-out/
graphify query "..."                 # consulta (desde la raíz del proyecto)
```

- Vive en `graphify-out/`, un grafo por proyecto. Se actualiza tras cambios de código.
- `graphify-out/` no se commitea: va en `.gitignore`.

## Reglas

- Este proyecto vive en `/mnt/datos/Proyectos/soporteti/`. Nada de copias en `~`, `Descargas` ni `/tmp`.
- Origen: importado de `Bitacora_TI_y_SoporteTI.zip`; esta es la **variante canónica integrada**
  con Bitácora TI. No mantener variantes paralelas.
- Contrato con Bitácora TI: `POST {server}/api/importar` con header `X-API-Token` y JSON
  `{"numero_activo","area","ubicacion","responsable","tecnico","nota","ficha": <collect_sysinfo>}`;
  modo offline: exportar `{"ficha": <collect_sysinfo>}` e importar en la web.
- `bitacora_ti.json` guarda servidor y token en texto plano junto al ejecutable: es intencional
  para uso en USB; no commitearlo ni copiarlo a repos.
- No instalar drivers/actualizar programas sin confirmación del usuario; respetar el flujo de la GUI.

## Estado

- [x] Importar variante Windows integrada con Bitácora TI
- [x] Tests de lógica pura (`python test_backend.py`) en verde
- [ ] Validar en Windows real: envío por red y export/import offline
- [ ] Unificar con `soporteti-linux` solo lo que tenga sentido (no forzar paridad)
