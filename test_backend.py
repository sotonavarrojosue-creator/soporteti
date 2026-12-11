"""Pruebas de los parsers y reglas puras del backend (corren en cualquier SO)."""
import unittest

import backend as b

WINGET_EN = """\r   -\r   \\\r   |\r
Name                  Id                    Version      Available    Source
-----------------------------------------------------------------------------
Git                   Git.Git               2.43.0       2.44.0       winget
7-Zip 23.01 (x64)     7zip.7zip             23.01        24.05        winget
Notepad++ (64-bit x64) Notepad++.Notepad++  8.6          8.6.4        winget
3 upgrades available.
"""

WINGET_ES = """Nombre                 Id                 Versión   Disponible   Origen
------------------------------------------------------------------------
Mozilla Firefox (x64)  Mozilla.Firefox    125.0     126.0        winget
Zoom Workplace         Zoom.Zoom          5.17.0    5.17.5       winget
2 actualizaciones disponibles.
Las siguientes actualizaciones de paquetes requieren destino explícito.
"""

SYSINFO = {
    "Name": "HMPJ-TI-014", "Manufacturer": "Dell Inc.", "Model": "OptiPlex 7090", "Serial": "ABC1234",
    "BiosVersion": "1.18.0", "BiosVendor": "Dell Inc.", "BiosDate": "2023-05-02", "FwMode": "UEFI",
    "SecureBoot": True, "OsCaption": "Microsoft Windows 11 Pro", "OsVersion": "23H2", "OsBuild": "22631.3447",
    "CpuName": "Intel Core i5-10505", "CpuCores": 6, "CpuThreads": 12, "RamGB": 15.8,
    "RamModules": {"GB": 16, "MHz": 3200, "Maker": "Samsung"},
    "Gpu": [{"Name": "Intel UHD 630", "Driver": "31.0.101"}],
    "Disks": {"Model": "SAMSUNG MZVL2512", "GB": 477},
    "Volumes": [{"Letter": "C:", "GB": 476, "FreeGB": 210}],
    "Net": [{"Desc": "Intel I219-LM", "IP": "10.1.2.3", "MAC": "AA:BB:CC:DD:EE:FF"}],
}


class Winget(unittest.TestCase):
    def test_ingles(self):
        r = b.parse_winget_table(WINGET_EN)
        self.assertEqual([x["id"] for x in r], ["Git.Git", "7zip.7zip", "Notepad++.Notepad++"])
        self.assertEqual(r[0]["version"], "2.43.0")
        self.assertEqual(r[0]["available"], "2.44.0")
        self.assertEqual(r[1]["name"], "7-Zip 23.01 (x64)")
        self.assertEqual(r[2]["source"], "winget")

    def test_espanol(self):
        r = b.parse_winget_table(WINGET_ES)
        self.assertEqual([x["id"] for x in r], ["Mozilla.Firefox", "Zoom.Zoom"])
        self.assertEqual(r[1]["available"], "5.17.5")

    def test_sin_actualizaciones(self):
        self.assertEqual(b.parse_winget_table("No se encontraron paquetes instalados."), [])
        self.assertEqual(b.parse_winget_table(""), [])

    def test_clean_line(self):
        self.assertEqual(b.clean_line("  -\r  \\\rInstalando 50%\r\n"), "Instalando 50%")
        self.assertEqual(b.clean_line("   -\r"), "")


class Sysinfo(unittest.TestCase):
    def test_headline(self):
        h = b.headline(SYSINFO)
        self.assertEqual(h["name"], "HMPJ-TI-014")
        self.assertEqual(h["bios"], "1.18.0")
        self.assertEqual(h["os"], "Microsoft Windows 11 Pro 23H2")
        self.assertIn("22631.3447", h["os_build"])

    def test_secciones_y_objeto_unico_como_lista(self):
        secs = dict(b.sysinfo_sections(SYSINFO))
        self.assertIn(("Version de BIOS", "1.18.0"), secs["BIOS / firmware"])
        self.assertIn(("Secure Boot", "Activado"), secs["BIOS / firmware"])
        self.assertIn(("Modulos RAM", "16 GB 3200 MHz"), secs["Procesador y memoria"])
        self.assertEqual(len(secs["Almacenamiento"]), 2)

    def test_datos_vacios_no_rompen(self):
        self.assertEqual(b.headline({})["name"], "-")
        self.assertIsInstance(b.sysinfo_text({}), str)

    def test_texto(self):
        t = b.sysinfo_text(SYSINFO)
        self.assertIn("== Equipo ==", t)
        self.assertIn("OptiPlex 7090", t)


class Drivers(unittest.TestCase):
    def test_as_list(self):
        self.assertEqual(b._as_list(None), [])
        self.assertEqual(b._as_list({"a": 1}), [{"a": 1}])
        self.assertEqual(b._as_list([1, 2]), [1, 2])

    def test_loads_con_ruido(self):
        self.assertEqual(b._loads("WARNING: x\n[{\"a\":1}]"), [{"a": 1}])
        self.assertIsNone(b._loads("  "))

    def test_guid_rechaza_inyeccion(self):
        with self.assertRaises(ValueError):
            b.install_wu_drivers(["x'; Remove-Item C:\\ -Recurse; '"], print)


class Oem(unittest.TestCase):
    def test_vendor(self):
        self.assertEqual(b.detect_vendor("Dell Inc."), "dell")
        self.assertEqual(b.detect_vendor("HP"), "hp")
        self.assertEqual(b.detect_vendor("Hewlett-Packard"), "hp")
        self.assertEqual(b.detect_vendor("LENOVO"), "lenovo")
        self.assertEqual(b.detect_vendor("Acer"), "acer")
        self.assertEqual(b.detect_vendor("Gigabyte"), "otro")

    def test_perfil_dell(self):
        p = b.oem_profile("Dell Inc.", "OptiPlex 7090", "ABC1234")
        self.assertTrue(p["auto"])
        self.assertIn("ABC1234", p["url"])
        self.assertEqual(p["winget_id"], "Dell.CommandUpdate.Universal")

    def test_perfil_otro_usa_busqueda(self):
        p = b.oem_profile("Gigabyte", "B550", "")
        self.assertFalse(p["auto"])
        self.assertIn("google.com", p["url"])

    def test_sin_modo_auto(self):
        with self.assertRaises(RuntimeError):
            b.run_oem(b.oem_profile("Acer", "X", "1"), "scan", print)


class TestBitacora(unittest.TestCase):
    def test_url_invalida(self):
        with self.assertRaises(RuntimeError):
            b.send_to_bitacora("10.0.0.5:5000", "t", {})

    def test_servidor_caido(self):
        with self.assertRaises(RuntimeError) as cm:
            b.send_to_bitacora("http://127.0.0.1:9", "t", {}, timeout=2)
        self.assertIn("No se pudo conectar", str(cm.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
