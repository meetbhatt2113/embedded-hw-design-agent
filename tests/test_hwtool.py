"""Run: python -m unittest discover -s tests -v"""
import json
import math
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hwtool.parsers import load  # noqa: E402
from hwtool.checks import run_checks  # noqa: E402
from hwtool.fab import get_profile  # noqa: E402
from hwtool.classify import parse_value, is_power, is_ground, voltage  # noqa: E402
from hwtool.gen.spec import load_spec  # noqa: E402
from hwtool.gen.kicad_sch import write_kicad_sch  # noqa: E402
from hwtool.gen.exports import write_kicad_net, write_protel_net  # noqa: E402
from hwtool import calc  # noqa: E402

FAB = get_profile()
EX = ROOT / "examples"


def ids(findings, sev=None):
    return {f.id for f in findings if sev is None or f.severity == sev}


def netsets(d):
    return {frozenset(nodes) for nodes in d.nets.values() if len(nodes) > 1}


class TestClassify(unittest.TestCase):
    def test_values(self):
        self.assertAlmostEqual(parse_value("4k7"), 4700)
        self.assertAlmostEqual(parse_value("100nF"), 100e-9)
        self.assertAlmostEqual(parse_value("10uF/16V"), 10e-6)
        self.assertAlmostEqual(parse_value("2R2"), 2.2)
        self.assertAlmostEqual(parse_value("1M"), 1e6)
        self.assertIsNone(parse_value("LED"))

    def test_nets(self):
        for n in ("+3V3", "3.3V", "VCC", "VDD_CORE", "+5V", "VBUS", "12V", "VBAT"):
            self.assertTrue(is_power(n), n)
        for n in ("GND", "AGND", "PGND", "VSS", "GNDA", "/sub/GND"):
            self.assertTrue(is_ground(n), n)
        for n in ("SDA", "LED_PWR", "RESET", "unconnected-(U1-Pad3)"):
            self.assertFalse(is_power(n), n)
        self.assertEqual(voltage("+3V3"), 3.3)
        self.assertEqual(voltage("3.3V"), 3.3)
        self.assertEqual(voltage("-12V"), -12)


class TestGenerateRoundTrip(unittest.TestCase):
    def test_spec_to_kicad_sch_and_back(self):
        spec, d, errors = load_spec(EX / "esp32_sensor" / "spec.json")
        self.assertEqual(errors, [])
        with tempfile.TemporaryDirectory() as td:
            sch = Path(td) / "t.kicad_sch"
            _, U = write_kicad_sch(d, sch)
            back = load(sch, use_cli=False)
            self.assertEqual(set(back.components), set(d.components))
            self.assertEqual(netsets(back), netsets(d), "schematic connectivity differs from spec")
            # NC pins carry the no_connect flag after round trip
            self.assertTrue(back.components["U1"].pins["4"].no_connect)
            net = Path(td) / "t.net"
            write_kicad_net(d, net, U)
            self.assertEqual(netsets(load(net)), netsets(d))
            prot = Path(td) / "t.NET"
            write_protel_net(d, prot)
            self.assertEqual(netsets(load(prot)), netsets(d))

    def test_good_design_has_no_errors(self):
        _, d, _ = load_spec(EX / "esp32_sensor" / "spec.json")
        f = run_checks([d], FAB)
        self.assertEqual(ids(f, "error"), set(), [x.title for x in f if x.severity == "error"])


class TestPinConflicts(unittest.TestCase):
    """S018: drivers on different parts fight; several pins of one part on the same net do not."""

    def _design(self, comps):
        from hwtool.gen.spec import spec_to_design
        base = [{"ref": "C1", "value": "10uF", "nets": ["VBUS", "GND"]}]
        return spec_to_design({"project": "t", "components": base + comps})[0]

    def test_one_part_with_several_power_out_pins_is_fine(self):
        d = self._design([{"ref": "J1", "value": "USB-C", "pins": [
            {"num": n, "name": "VBUS", "net": "VBUS", "type": "power_out"} for n in ("A4", "A9", "B4", "B9")] +
            [{"num": "A1", "name": "GND", "net": "GND", "type": "passive"}]}])
        self.assertNotIn("S018", ids(run_checks(d, FAB)))

    def test_two_regulators_on_one_rail_are_flagged(self):
        reg = lambda ref: {"ref": ref, "value": "LDO", "pins": [
            {"num": "1", "name": "VIN", "net": "+12V", "type": "power_in"},
            {"num": "2", "name": "GND", "net": "GND", "type": "power_in"},
            {"num": "3", "name": "VOUT", "net": "VBUS", "type": "power_out"}]}
        d = self._design([reg("U1"), reg("U2")])
        self.assertIn("S018", ids(run_checks(d, FAB), "warning"))


class TestPowerBudget(unittest.TestCase):
    def _review(self, path, loads=None):
        _, d, _ = load_spec(path)
        d.cfg = {"loads": loads or {}}
        return d, run_checks(d, FAB)

    def test_module_load_fills_regulator_temperature_check(self):
        d, fs = self._review(EX / "esp32_sensor" / "spec.json")
        s035 = [f for f in fs if f.id == "S035"]
        self.assertEqual([f.severity for f in s035], ["info"])
        self.assertIn("500 mA of 1 A", s035[0].detail)             # ESP32 module 0.5 A on a 1 A AMS1117
        self.assertAlmostEqual(d.rail_current["+3V3"], 0.5, places=2)
        self.assertNotIn("rail current unknown", " ".join(f.title for f in fs if f.id == "S034"))

    def test_overload_is_an_error_and_80_percent_a_warning(self):
        _, fs = self._review(EX / "rp2040_minimal" / "spec.json", {"U1": 550, "U4": 100})   # 650 mA on 600 mA
        self.assertIn("S035", ids(fs, "error"))
        _, fs = self._review(EX / "rp2040_minimal" / "spec.json", {"U1": 450, "U4": 50})    # 500 mA = 83 %
        self.assertIn("S035", ids(fs, "warning"))
        self.assertNotIn("S035", ids(fs, "error"))

    def test_buck_carries_the_load_through_the_oring_diode(self):
        _, fs = self._review(ROOT / "designs" / "esp32_relay" / "spec.json", {"U5": 20, "U7": 20, "K*": 80})
        detail = next(f.detail for f in fs if f.id == "S035")
        self.assertRegex(detail, r"\+5V_BUCK from U1 AP63205WU-7: \d+ mA of 2 A")
        self.assertNotIn("lower bound", detail.split(";")[1])     # +3V3 complete once U5 / U7 are given


class TestRoute(unittest.TestCase):
    """Freerouting itself is external; these tests check the DSN export and the SES import around it."""

    def test_dsn_session_round_trip_keeps_every_track(self):
        from hwtool import route, sexpr
        src = EX / "mini_pcb" / "mini.kicad_pcb"
        orig = load(str(src))
        self.assertTrue(orig.tracks)
        with tempfile.TemporaryDirectory() as td:
            dsn, summary = route.export_dsn(src, FAB, Path(td) / "mini.dsn")
            root = sexpr.parse(dsn.read_text(encoding="utf-8"))
            # pins sit at board coordinates with Y negated (um)
            pad = orig.pads[0]
            img = next(i for i in sexpr.findall(sexpr.find(root, "library"), "image") if i[1] == f"IMG_{pad.ref}")
            pin = next(p for p in sexpr.findall(img, "pin") if p[2] == pad.num)
            self.assertAlmostEqual(float(pin[3]), pad.x * 1000, delta=0.2)
            self.assertAlmostEqual(float(pin[4]), -pad.y * 1000, delta=0.2)
            # build the session Freerouting would write from the DSN wiring, import it, compare
            by_net = {}
            for w in sexpr.findall(sexpr.find(root, "wiring"), "wire"):
                path, net = sexpr.find(w, "path"), sexpr.val(w, "net")
                by_net.setdefault(net, []).append("(wire (path " + " ".join(str(x) for x in path[1:]) + "))")
            ses = Path(td) / "mini.ses"
            ses.write_text("(session mini (routes (resolution um 1) (network_out " + " ".join(
                f'(net "{n}" {" ".join(ws)})' for n, ws in by_net.items()) + ")))", encoding="utf-8")
            out = Path(td) / "routed.kicad_pcb"
            counts = route.import_ses(src, ses, out)
            back = load(str(out))
        key = lambda t: (t.net, t.layer, round(t.width, 3), tuple(sorted([(round(t.x1, 3), round(t.y1, 3)),
                                                                           (round(t.x2, 3), round(t.y2, 3))])))
        routed = [t for t in orig.tracks if t.net]
        self.assertEqual(counts["segments"], len(routed))
        self.assertEqual(sorted(map(key, back.tracks)), sorted(map(key, routed)))
        self.assertEqual(len(back.components), len(orig.components))   # footprints untouched

    def test_session_units_and_vias(self):
        from hwtool import route
        with tempfile.TemporaryDirectory() as td:
            ses = Path(td) / "x.ses"
            ses.write_text('(session x (routes (resolution um 10) (library_out (padstack "Via[0-1]_600:300_um" '
                           '(shape (circle F.Cu 6000 0 0)))) (network_out (net GND (wire (path B.Cu 2500 100000 '
                           '-200000 120000 -200000)) (via "Via[0-1]_600:300_um" 120000 -200000)))))', encoding="utf-8")
            wires, vias = route.read_ses(ses)
        self.assertEqual(wires, [("GND", "B.Cu", 0.25, [(10.0, 20.0), (12.0, 20.0)])])
        self.assertEqual(vias, [("GND", 12.0, 20.0, 0.6, 0.3)])

    def test_freerouting_is_run_offline(self):
        from hwtool.route import freerouting_args
        args = freerouting_args("b.dsn", "b.ses", "b.kicad_pcb", 20)
        self.assertIn("--feature_flags.offline_mode=true", args)
        self.assertIn("--gui.enabled=false", args)
        self.assertEqual(args[:4], ["-de", "b.dsn+b.kicad_pcb", "-do", "b.ses"])
        self.assertIn("--router.neck_width_um=127", freerouting_args("b.dsn", "b.ses", None, 20, 0.127))


class TestNewRules(unittest.TestCase):
    """S043 reverse polarity and S044 debug access: fire on the bench cases, stay quiet on fixed variants."""

    def _spec(self, path, edit):
        from hwtool.gen.spec import spec_to_design
        s = json.loads((ROOT / path).read_text(encoding="utf-8"))
        edit(s["components"])
        return spec_to_design(s)[0]

    def test_series_diode_or_pfet_clears_s043(self):
        def diode(comps):
            for c in comps:
                if c["ref"] == "F1":
                    c["nets"] = ["+12V_D", "+12V"]
            comps.append({"ref": "D9", "value": "SS34", "footprint": "Diode_SMD:D_SMA",
                          "pins": [{"num": "1", "name": "K", "net": "+12V_D"}, {"num": "2", "name": "A", "net": "+12V_IN"}]})
        self.assertNotIn("S043", ids(run_checks(self._spec("bench/reverse_polarity/spec.json", diode), FAB)))

        def pfet(comps):
            for c in comps:
                if c["ref"] == "F1":
                    c["nets"] = ["+12V_P", "+12V"]
            comps.append({"ref": "Q9", "value": "AO3401A", "footprint": "Package_TO_SOT_SMD:SOT-23",
                          "pins": [{"num": "1", "name": "G", "net": "GND"}, {"num": "2", "name": "S", "net": "+12V_P"},
                                   {"num": "3", "name": "D", "net": "+12V_IN"}]})
        self.assertNotIn("S043", ids(run_checks(self._spec("bench/reverse_polarity/spec.json", pfet), FAB)))

    def test_output_headers_are_not_supply_inputs(self):
        for ex in ("rp2040_minimal", "stm32f103_usb", "lipo_charger_mcp73831"):   # +5V / +3V3 / VBAT headers
            _, d, _ = load_spec(EX / ex / "spec.json")
            self.assertNotIn("S043", ids(run_checks(d, FAB)), ex)

    def test_debug_pins_left_open_is_info_and_series_resistor_counts(self):
        def open_pins(comps):
            comps[:] = [c for c in comps if c["ref"] != "J2"]
            for c in comps:
                if c["ref"] == "U1":
                    for p in c["pins"]:
                        if p["net"] in ("SWDIO", "SWCLK"):
                            p["net"] = "NC"
        fs = run_checks(self._spec("examples/stm32f103_usb/spec.json", open_pins), FAB)
        self.assertEqual({f.severity for f in fs if f.id == "S044"}, {"info"})

        def via_resistor(comps):
            for c in comps:
                if c["ref"] == "J2":
                    c["pins"] = {k: ("SWDIO_H" if v == "SWDIO" else v) for k, v in c["pins"].items()}
            comps.append({"ref": "R99", "value": "22R", "footprint": "Resistor_SMD:R_0402_1005Metric",
                          "nets": ["SWDIO", "SWDIO_H"]})
        self.assertNotIn("S044", ids(run_checks(self._spec("examples/stm32f103_usb/spec.json", via_resistor), FAB)))


class TestJlcParts(unittest.TestCase):
    CSV = ("LCSC Part,First Category,MFR.Part,Package,Library Type,Stock\n"
           "C1,MCU,RP2040,LQFN-56,Extended,25000\n"
           "C2,LDO,AP2112K-3.3TRG1,SOT-23-5,Basic,9000\n"
           "C3,Flash,W25Q16JVSSIQ,SOIC-8,Extended,3\n")

    def test_stock_type_and_lcsc_suggestions(self):
        from hwtool import bomcheck
        _, d, _ = load_spec(EX / "rp2040_minimal" / "spec.json")
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "jlc.csv"
            f.write_text(self.CSV, encoding="utf-8")
            jlc = bomcheck.load_jlc_parts(f)
        rows, _ = bomcheck.check(d, {}, fab="jlcpcb_2layer")
        extended = bomcheck.check_jlc(rows, d, jlc, boards=5)
        by = {r["mpn"]: r for r in rows}
        self.assertEqual(extended, 2)
        self.assertEqual(by["AP2112K-3.3TRG1"]["jlc_type"], "Basic")
        self.assertIn("add LCSC number C2", by["AP2112K-3.3TRG1"]["issues"])
        self.assertNotIn("no LCSC number", by["AP2112K-3.3TRG1"]["issues"])
        self.assertIn("JLCPCB stock 3 < 5 needed", by["W25Q16JVSSIQ"]["issues"])
        self.assertIn("not in the JLCPCB parts list", by["USBLC6-2SC6"]["issues"])
        self.assertIn("2 Extended part(s)", bomcheck.to_markdown(d.name, rows, False, extended))

    def test_unknown_columns_are_refused(self):
        from hwtool import bomcheck
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "x.csv"
            f.write_text("a,b\n1,2\n", encoding="utf-8")
            with self.assertRaises(SystemExit):
                bomcheck.load_jlc_parts(f)


class TestKicadPlugin(unittest.TestCase):
    """The plugin runs inside KiCad; here pcbnew is replaced by a stand-in with the calls the plugin uses."""

    def test_install_and_run_with_stand_in_pcbnew(self):
        import types
        import webbrowser
        from hwtool.kicad_plugin import install
        calls = {}
        fake = types.ModuleType("pcbnew")
        fake.ActionPlugin = type("ActionPlugin", (), {"register": lambda self: calls.setdefault("plugin", self)})
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "proj"
            proj.mkdir()
            (proj / "mini.kicad_pcb").write_bytes((EX / "mini_pcb" / "mini.kicad_pcb").read_bytes())
            fake.GetBoard = lambda: types.SimpleNamespace(GetFileName=lambda: str(proj / "mini.kicad_pcb"))
            target = install(Path(td) / "plugins")
            self.assertTrue((target / "hwtool" / "cli.py").exists() and (target / "icon.png").exists())
            saved = sys.modules.get("pcbnew"), webbrowser.open
            sys.modules["pcbnew"] = fake
            webbrowser.open = lambda url: calls.setdefault("opened", url)
            sys.path.insert(0, str(target.parent))
            try:
                import importlib
                mod = importlib.import_module("hwtool_review")
                p = calls["plugin"]
                p.defaults()
                self.assertEqual(p.name, "Review with hwtool")
                p.Run()
            finally:
                sys.path.remove(str(target.parent))
                sys.modules.pop("hwtool_review", None)
                webbrowser.open = saved[1]
                if saved[0] is None:
                    sys.modules.pop("pcbnew", None)
            report = proj / "mini_hwtool_review.html"
            self.assertTrue(report.exists())
            self.assertIn("opened", calls)
            self.assertIn("P001", report.read_text(encoding="utf-8"))   # planted bug in mini_pcb found
            del mod


class TestKicadIpcPlugin(unittest.TestCase):
    def test_manifest_follows_the_kicad_schema_and_entry_point_reviews(self):
        import importlib.util
        import types
        import webbrowser
        from hwtool.kicad_plugin import install
        with tempfile.TemporaryDirectory() as td:
            target = install(Path(td) / "plugins", ipc=True)
            m = json.loads((target / "plugin.json").read_text(encoding="utf-8"))
            for k in ("identifier", "name", "description", "runtime", "actions"):   # required by the schema
                self.assertIn(k, m)
            self.assertRegex(m["identifier"], r"^[a-zA-Z][-_a-zA-Z0-9.]{0,98}[a-zA-Z0-9]$")
            self.assertIn(m["runtime"]["type"], ("python", "exec"))
            for act in m["actions"]:
                for k in ("identifier", "name", "description", "entrypoint"):
                    self.assertIn(k, act)
                self.assertRegex(act["identifier"], r"^[a-zA-Z][-_a-zA-Z0-9.]{0,48}[a-zA-Z0-9]$")
                self.assertTrue((target / act["entrypoint"]).exists())
                for icon in act["icons-light"] + act["icons-dark"]:
                    self.assertTrue((target / icon).exists())
            self.assertIn("kicad-python", (target / "requirements.txt").read_text(encoding="utf-8"))
            proj = Path(td) / "proj"
            proj.mkdir()
            (proj / "mini.kicad_pcb").write_bytes((EX / "mini_pcb" / "mini.kicad_pcb").read_bytes())
            board = types.SimpleNamespace(name="mini.kicad_pcb",
                                          get_project=lambda: types.SimpleNamespace(path=str(proj)))
            kicad = types.SimpleNamespace(get_board=lambda: board)   # stand-in for kipy.KiCad
            spec = importlib.util.spec_from_file_location("hwtool_review_ipc", target / "hwtool_review_ipc.py")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            opened, saved = [], webbrowser.open
            webbrowser.open = opened.append
            try:
                report, counts = mod.main(kicad)
            finally:
                webbrowser.open = saved
            self.assertEqual(Path(report).name, "mini_hwtool_review.html")
            self.assertGreater(counts["error"], 0)
            self.assertEqual(len(opened), 1)


class TestReportFormats(unittest.TestCase):
    def setUp(self):
        self.d = load(str(EX / "bad_stm32" / "bad_stm32_protel.NET"))
        self.f = run_checks(self.d, FAB)

    def test_baseline_hides_known_findings_only(self):
        from hwtool.report import split_baseline, to_json
        base = to_json([self.d], self.f[1:], FAB)               # the first finding is "new"
        new, known = split_baseline(self.f, base)
        self.assertEqual([x.id for x in new], [self.f[0].id])
        self.assertEqual(known, len(self.f) - 1)
        self.assertEqual(split_baseline(self.f, "not json")[1], 0)

    def test_github_annotations(self):
        from hwtool.report import to_github_annotations
        lines = to_github_annotations([self.d], self.f).splitlines()
        self.assertEqual(len(lines), sum(x.severity in ("error", "warning") for x in self.f))
        self.assertTrue(lines[0].startswith("::error file="), lines[0])
        self.assertIn("bad_stm32_protel.NET", lines[0])
        self.assertIn("%0AFix: ", lines[0])                 # multi-line message escaped onto one line

    def test_html_report_is_self_contained(self):
        from hwtool.report import to_html
        page = to_html([self.d], self.f, FAB)
        self.assertTrue(page.startswith("<!DOCTYPE html>"))
        self.assertEqual(page.count('class="f '), len(self.f))
        self.assertNotIn("<script src", page)
        self.assertNotIn(str(ROOT), page)

    def test_per_folder_grouping(self):
        from hwtool.cli import review_folders
        folder = (EX / "bad_stm32").as_posix()
        g = dict(review_folders(["a/b.kicad_sch", "a/b.kicad_pcb", "c/spec.json", "c/bom.csv", folder]))
        self.assertEqual(g["a"], ["a"])                      # KiCad file -> whole project folder
        self.assertEqual(g["c"], ["c/spec.json", "c/bom.csv"])
        self.assertEqual(g[folder], [str(Path(folder))])   # a folder is reviewed as it is


class TestBadDesign(unittest.TestCase):
    def test_planted_bugs_found(self):
        d = load(EX / "bad_stm32" / "bad_stm32_protel.NET")
        self.assertEqual(d.fmt.split()[0], "protel_netlist")
        f = run_checks([d], FAB)
        titles = " | ".join(x.title for x in f)
        for rule in ("S001", "S002", "S004", "S006", "S010", "S011", "S012", "S013", "S015"):
            self.assertIn(rule, ids(f), titles)
        self.assertIn("CC1 and CC2 tied", titles)
        self.assertIn("LED D1", titles)
        self.assertIn("output capacitance only 1uF", titles)
        self.assertIn("input capacitor on 'VBUS'", titles)


class TestPCB(unittest.TestCase):
    def test_mini_board(self):
        d = load(EX / "mini_pcb" / "mini.kicad_pcb")
        self.assertTrue(d.has_layout)
        self.assertEqual(d.copper_layers, 2)
        self.assertEqual(d.outline, (10.0, 10.0, 50.0, 40.0))
        f = run_checks([d], FAB)
        for rule in ("P001", "P002", "P003", "P006", "P007"):
            self.assertIn(rule, ids(f))
        unrouted = next(x for x in f if x.id == "P006")
        self.assertEqual(set(unrouted.nets), {"GND", "+3V3"})  # SIG is routed

    def test_track_running_over_pad_connects(self):
        from hwtool.model import Design, Pad, Track
        from hwtool.checks.pcb import _islands
        d = Design(has_layout=True)
        d.pads = [Pad("U1", "1", "S", 0, 0, 0.5, 0.5, ("F.Cu",)), Pad("R1", "1", "S", 5, 0.1, 0.4, 0.6, ("F.Cu",)),
                  Pad("J1", "1", "S", 10, 0, 0.5, 0.5, ("F.Cu",))]
        d.tracks = [Track("S", 0.1, "F.Cu", 0, 0, 10, 0)]  # passes through R1.1 without ending on it
        self.assertEqual(_islands(d), {})
        d.tracks = [Track("S", 0.1, "B.Cu", 0, 0, 10, 0)]  # other layer: SMD pads are not joined
        self.assertEqual(_islands(d), {"S": 3})


class TestOtherFormats(unittest.TestCase):
    def _load(self, name, text):
        td = tempfile.mkdtemp()
        p = Path(td) / name
        p.write_text(text, encoding="utf-8")
        return load(p)

    def test_telesis(self):
        d = self._load("x.net", "$PACKAGES\n'0603' ! '10k' ; R1\nSOT23 ! BSS138 ; Q1\n$NETS\n'GND' ; R1.2 Q1.2 ,\n Q1.3\n"
                                "SIG ; R1.1 Q1.1\n$END\n")
        self.assertEqual(d.components["R1"].value, "10k")
        self.assertEqual(set(d.nets["GND"]), {("R1", "2"), ("Q1", "2"), ("Q1", "3")})

    def test_pads(self):
        d = self._load("x.asc", "*PADS-PCB*\n*PART*\nR1 RES@0603\nU1 LQFP48\n*NET*\n*SIGNAL* GND\nR1.2 U1.8\n*END*\n")
        self.assertEqual(d.components["R1"].footprint, "0603")
        self.assertEqual(d.nets["GND"], [("R1", "2"), ("U1", "8")])

    def test_eagle(self):
        xml = """<?xml version="1.0"?><eagle><drawing><schematic><libraries><library name="rcl"><devicesets>
        <deviceset name="R"><devices><device name="0603" package="R0603"/></devices></deviceset></devicesets>
        </library></libraries><parts><part name="R1" library="rcl" deviceset="R" device="0603" value="10k"/></parts>
        <sheets><sheet><nets><net name="GND"><segment><pinref part="R1" gate="G$1" pin="2"/></segment></net></nets>
        </sheet></sheets></schematic></drawing></eagle>"""
        d = self._load("x.sch", xml)
        self.assertEqual(d.components["R1"].footprint, "R0603")
        self.assertEqual(d.nets["GND"], [("R1", "2")])

    def test_bom(self):
        d = self._load("bom.csv", "Comment,Designator,Footprint,Quantity\n100nF,\"C1, C2, C3\",0402,3\n10k,R1-R3,0603,2\n")
        self.assertEqual(set(d.components), {"C1", "C2", "C3", "R1", "R2", "R3"})
        f = run_checks([d], FAB)
        self.assertTrue(any("Qty 2" in x.detail for x in f))


class TestAltium(unittest.TestCase):
    """Native .SchDoc / .PcbDoc / .PrjPcb. Fixtures (with planted bugs) come from tests/altium_fixtures.py."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(Path(__file__).parent))
        import altium_fixtures as af
        cls.af = af
        cls.dir = Path(tempfile.mkdtemp())
        cls.prj = af.make_project(cls.dir)

    def test_cfb_roundtrip(self):
        from hwtool.parsers.cfb import read_cfb, write_cfb
        s = {"A/Data": b"x" * 5000, "A/Header": b"\x01\0\0\0", "B/C/Data": b"", "FileHeader": b"hi" * 3000}
        self.assertEqual(read_cfb(write_cfb(s)), s)

    def test_schdoc_connectivity(self):
        d = load(self.dir / "demo.SchDoc")
        self.assertEqual(d.fmt, "altium_sch")
        self.assertEqual(set(d.nets["+3V3"]), {("U1", "1"), ("C1", "1")})  # T-junction onto a wire
        self.assertEqual(set(d.nets["GND"]), {("U1", "2"), ("C1", "2"), ("D1", "K")})
        self.assertEqual(set(d.nets["LED"]), {("U1", "3"), ("R1", "1")})  # label mid-wire
        self.assertNotEqual(d.components["J1"].pins["1"].net, "LED")  # crossing without junction
        self.assertTrue(d.components["J1"].pins["2"].no_connect)  # No-ERC flag
        self.assertEqual(set(d.components["U2"].pins), {"1", "2"})  # multi-part merged, current part only
        self.assertEqual(d.duplicate_refs, ["R2"])
        u1 = d.components["U1"]
        self.assertEqual((u1.value, u1.footprint, u1.mpn), ("STM32G030F6P6", "TSSOP20", "STM32G030F6P6"))
        self.assertEqual(u1.pins["1"].type, "power_in")

    def test_ascii_schdoc_matches_binary(self):
        self.af.make_schdoc(self.dir / "ascii.SchDoc", ascii_=True)
        self.assertEqual(load(self.dir / "ascii.SchDoc").nets, load(self.dir / "demo.SchDoc").nets)

    def test_pcbdoc(self):
        d = load(self.dir / "demo.PcbDoc")
        self.assertTrue(d.has_layout)
        self.assertEqual(d.copper_layers, 2)
        self.assertEqual(d.outline, (0.0, -20.32, 25.4, 0.0))
        self.assertEqual((d.components["U1"].value, d.components["C1"].layer), ("STM32G030F6P6", "B.Cu"))
        self.assertEqual(set(d.nets["GND"]), {("U1", "2"), ("C1", "2"), ("J1", "1")})
        self.assertNotIn(("GND", ("Plane1.Cu",)), {(z.net, z.layers) for z in d.zones})  # stale plane ignored
        f = run_checks([d], FAB)
        for rule in ("P001", "P002", "P003", "P006"):
            self.assertIn(rule, ids(f))
        self.assertEqual(next(x for x in f if x.id == "P006").nets, ["LED"])  # GND joined by the pour

    def test_project_review(self):
        from hwtool.parsers import load_inputs
        for src in (self.prj, self.dir):
            ds = load_inputs([src])
            self.assertEqual([d.fmt for d in ds], ["altium_sch", "altium_pcb"])
        f = run_checks(ds, FAB)
        for rule in ("S001", "S007", "S014", "X001", "P006"):
            self.assertIn(rule, ids(f))
        self.assertNotIn("X002", ids(f))  # values agree where both sides have one
        miss = next(x for x in f if x.id == "X001" and x.severity == "error")
        self.assertEqual(set(miss.refs), {"D1", "R1", "R2", "U2"})


class TestPCBGen(unittest.TestCase):
    def test_initial_board_matches_netlist(self):
        from hwtool.gen.kicad_pcb import write_kicad_pcb
        _, d, _ = load_spec(EX / "esp32_sensor" / "spec.json")
        with tempfile.TemporaryDirectory() as td:
            pcb = Path(td) / "t.kicad_pcb"
            rep = write_kicad_pcb(d, pcb, download=False)  # offline: cached/local footprints or placeholders
            self.assertEqual(rep["pin_mismatch"], {})
            back = load(pcb)
            self.assertTrue(back.has_layout and back.outline)
            self.assertEqual(netsets(back), netsets(d), "pad nets differ from schematic")
            f = run_checks([back], FAB)
            self.assertIn("P006", ids(f))  # unrouted, as expected for an initial placement

    def test_ring_place_puts_each_cap_beside_its_supply_pad(self):
        from hwtool.gen.kicad_pcb import _ring_place
        box = (-4.0, -4.0, 4.0, 4.0)                       # 8 x 8 mm IC
        pads = [(-3.5, -2.0, "+3V3"), (3.5, 1.0, "+3V3"), (0.0, 3.5, "+1V1")]
        caps = [(f"C{i}", 1.6, 0.9, {"+3V3"}) for i in range(1, 3)] + [("C3", 1.6, 0.9, {"+1V1"})]
        pos = _ring_place(box, pads, caps)
        self.assertEqual(set(pos), {"C1", "C2", "C3"})
        near = {c: min(math.hypot(x - px, y - py) for px, py, n in pads if n in rails)
                for (c, _, _, rails), (x, y) in ((cap, pos[cap[0]]) for cap in caps)}
        self.assertTrue(all(v < 2.0 for v in near.values()), near)
        rects = [(x - .8, y - .45, x + .8, y + .45) for x, y in pos.values()]
        for i, a in enumerate(rects):                     # no overlap with the IC or each other
            self.assertFalse(a[2] > box[0] and a[0] < box[2] and a[3] > box[1] and a[1] < box[3])
            for b in rects[i + 1:]:
                self.assertFalse(a[2] > b[0] and a[0] < b[2] and a[3] > b[1] and a[1] < b[3])
        self.assertNotIn("T", "".join("T" for x, y in _ring_place(box, [(0, -3.5, "V")], [("C", 1, 1, {"V"})],
                                                                    forbid="T").values() if y < box[1]))

    def test_crystal_and_decoupling_are_grouped_with_their_mcu(self):
        # grouping is independent of footprint sizes (offline runs use placeholder footprints)
        from hwtool.classify import kind
        from hwtool.gen.kicad_pcb import _groups
        _, d, _ = load_spec(EX / "rp2040_minimal" / "spec.json")
        groups = _groups(d, {r: kind(c) for r, c in d.components.items()})
        self.assertNotIn("Y1", groups)                     # no longer a block of its own
        self.assertIn("Y1", groups["U1"])
        # caps on a shared rail are shared by supply-pin count: the RP2040 (11 supply pins) gets most of C3-C15,
        # the flash on the same 3V3 rail gets its share
        rp_caps = {f"C{i}" for i in range(3, 16)}
        self.assertGreaterEqual(len(rp_caps & set(groups["U1"])), 9)
        self.assertTrue(any(kind(d.components[m]) == "capacitor" for m in groups["U4"]))


class TestGerber(unittest.TestCase):
    def test_refuses_unrouted_and_preview_is_wellformed(self):
        import re
        import zipfile
        from hwtool.gerber import make_fab_package
        board = EX / "mini_pcb" / "mini.kicad_pcb"
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(SystemExit):
                make_fab_package(board, Path(td) / "g", prefer_kicad=False)
            r = make_fab_package(board, Path(td) / "g", force=True, prefer_kicad=False)
            self.assertIn("UNROUTED_PREVIEW", r["zip"].name)
            names = set(zipfile.ZipFile(r["zip"]).namelist())
            for ext in ("GTL", "GBL", "GTS", "GBS", "GTO", "GBO", "GTP", "GBP", "GM1"):
                self.assertIn(f"mini.{ext}", names)
            self.assertIn("mini-PTH.drl", names)
            for f in r["files"]:
                t = f.read_text()
                if f.suffix == ".drl":
                    self.assertTrue(t.startswith("M48") and t.rstrip().endswith("M30"))
                    continue
                self.assertTrue(t.rstrip().endswith("M02*"), f.name)
                self.assertIn("%FSLAX46Y46*%", t)
                defined = set(re.findall(r"%ADD(\d+)C,", t))
                used = set(re.findall(r"^D(\d+)\*$", t, re.M))
                self.assertLessEqual(used, defined, f.name)
                self.assertEqual(t.count("G36*"), t.count("G37*"), f.name)
                for line in t.splitlines():  # every body line is a known command
                    self.assertRegex(line, r"^(G04 .*|%.*%|G0[1-3]\*|G3[67]\*|D\d+\*|X-?\d+Y-?\d+D0[123]\*|M02\*)$")
            gtl = (Path(td) / "g" / "mini.GTL").read_text()
            self.assertIn("D03*", gtl)  # via flash
            self.assertIn("D01*", gtl)  # tracks
            cpl = r["cpl"].read_text().splitlines()
            self.assertEqual(cpl[0], "Designator,Mid X,Mid Y,Layer,Rotation")


class TestPDF(unittest.TestCase):
    def test_pdfs(self):
        from hwtool.pdfgen import to_pdf
        _, d, _ = load_spec(EX / "esp32_sensor" / "spec.json")
        with tempfile.TemporaryDirectory() as td:
            sch = Path(td) / "t.kicad_sch"
            write_kicad_sch(d, sch)
            for src in (sch, EX / "mini_pcb" / "mini.kicad_pcb", ROOT / "README.md"):
                out, _ = to_pdf(src, Path(td) / (src.stem + ".pdf"), prefer_kicad=False)
                data = out.read_bytes()
                self.assertTrue(data.startswith(b"%PDF-1.4") and data.rstrip().endswith(b"%%EOF"), src)
                self.assertGreater(len(data), 1000)
            # layout set: assembly top + one page per copper layer + fabrication drawing
            out, _ = to_pdf(EX / "mini_pcb" / "mini.kicad_pcb", Path(td) / "m.pdf")
            self.assertEqual(out.read_bytes().count(b"/Type /Page "), 4)


def _big_design(copies=4):
    """Several renamed copies of the sensor board on shared power rails: forces a multi-sheet schematic."""
    import copy
    from hwtool.classify import is_ground, is_power
    spec = json.loads((EX / "esp32_sensor" / "spec.json").read_text(encoding="utf-8"))
    comps = []
    for k in range(copies):
        for c in spec["components"]:
            c = copy.deepcopy(c)
            c["ref"] = re.sub(r"(\d+)$", lambda m: str(int(m.group(1)) + 100 * (k + 1)), c["ref"])

            def ren(net):
                return net if net in (None, "NC") or is_power(net) or is_ground(net) else f"CH{k}_{net}"
            if isinstance(c.get("pins"), list):
                for p in c["pins"]:
                    p["net"] = ren(p.get("net"))
            elif isinstance(c.get("pins"), dict):
                c["pins"] = {n: ren(v) for n, v in c["pins"].items()}
            if "nets" in c:
                c["nets"] = [ren(n) for n in c["nets"]]
            comps.append(c)
    spec["components"], spec["project"] = comps, "big"
    from hwtool.gen.spec import spec_to_design
    return spec_to_design(spec)[0]


class TestSchematicDrawing(unittest.TestCase):
    def test_symbols_cover_every_pin(self):
        from hwtool.gen.symbols import make_symbol
        _, d, _ = load_spec(EX / "esp32_sensor" / "spec.json")
        for ref, c in d.components.items():
            s = make_symbol(c)
            self.assertEqual({p.num for p in s.pins}, set(c.pins), ref)
        self.assertEqual(make_symbol(d.components["R1"]).kind, "resistor")
        self.assertEqual(make_symbol(d.components["U1"]).kind, "ic")
        led = make_symbol(d.components["D1"])  # LED: anode drawn on top
        self.assertEqual(d.components["D1"].pins[led.top].name.upper()[:1], "A")

    def test_power_ports_and_blocks(self):
        from hwtool import sexpr
        from hwtool.sexpr import findall
        _, d, _ = load_spec(EX / "esp32_sensor" / "spec.json")
        with tempfile.TemporaryDirectory() as td:
            sch = Path(td) / "t.kicad_sch"
            root, U = write_kicad_sch(d, sch, info={"drawn_by": "QA", "doc_number": "DOC-1"})
            self.assertEqual(len(U.sheets), 1)
            tree = sexpr.parse(sch.read_text(encoding="utf-8"))
            values = {p[2] for s in findall(tree, "symbol") for p in findall(s, "property") if p[1] == "Value"}
            self.assertTrue({"GND", "+3V3"} <= values)                      # power ports, not text labels
            self.assertNotIn("GND", {lb[1] for lb in findall(tree, "label")})
            titles = [t[1] for t in findall(tree, "text")]
            self.assertTrue(any(t.startswith("Power Supply") for t in titles), titles)
            self.assertTrue(any("USB" in t for t in titles), titles)
            self.assertIn("DOC-1", sch.read_text(encoding="utf-8"))

    def test_multi_sheet_round_trip(self):
        from hwtool.gen.kicad_sch import symbol_paths
        from hwtool.gen.exports import write_kicad_net
        d = _big_design()
        with tempfile.TemporaryDirectory() as td:
            sch = Path(td) / "big.kicad_sch"
            root, U = write_kicad_sch(d, sch)
            self.assertGreater(len(U.sheets), 2)                             # cover + several sheets
            back = load(sch, use_cli=False)
            self.assertEqual(set(back.components), set(d.components))
            self.assertEqual(netsets(back), netsets(d), "multi-sheet connectivity differs from the spec")
            paths = symbol_paths(d)                                          # what the PCB links to
            self.assertEqual({r: p[0] for r, p in paths.items()}, U.paths)
            write_kicad_net(d, Path(td) / "big.net", U)
            self.assertEqual(netsets(load(Path(td) / "big.net")), netsets(d))
            from hwtool.pdfgen import to_pdf
            out, _ = to_pdf(sch, Path(td) / "big.pdf")
            self.assertEqual(out.read_bytes().count(b"/Type /Page "), len(U.sheets))


class TestCalc(unittest.TestCase):
    def test_trace(self):
        w, _ = calc.trace_width_ipc2221(1.0)
        self.assertAlmostEqual(w, 0.30, delta=0.03)

    def test_led(self):
        r, _ = calc.led_resistor(3.3, 2.0, 2)
        self.assertAlmostEqual(r, 650)


class TestProfessional(unittest.TestCase):
    def test_benchmark_all_cases_pass(self):
        from hwtool import bench
        results = bench.run(ROOT / "bench")
        self.assertGreaterEqual(len(results), 6)
        self.assertTrue(all(r["passed"] for r in results), bench.to_text(results))

    def test_waivers_need_reason_and_approver(self):
        from hwtool.checks import Finding
        from hwtool.config import apply_waivers
        f1 = Finding("S004", "warning", "I2C", "", "", ["U1"], ["SCL"])
        f2 = Finding("S004", "warning", "I2C", "", "", ["U2"], ["SDA2"])
        active, waived = apply_waivers([f1, f2], [{"rule": "S004", "nets": ["SCL"], "reason": "off-board pull-ups",
                                                   "approved_by": "QA"}])
        self.assertEqual(([f.nets for f in active], len(waived)), ([["SDA2"]], 1))
        active, waived = apply_waivers([f1], [{"rule": "S004", "reason": "no approver"}])
        self.assertEqual((len(active), len(waived)), (1, 0))

    def test_config_found_upwards_and_applied(self):
        from hwtool import config as cfgmod
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "p"
            (proj / "output").mkdir(parents=True)
            (proj / "hwtool.json").write_text(json.dumps({"hv_nets": {"AC_*": {"v": 230}},
                                                          "rails": {"+3V3": {"current_a": 0.5}}}), encoding="utf-8")
            cfg = cfgmod.load([proj / "output" / "x.kicad_pcb"])
            _, d, _ = load_spec(EX / "esp32_sensor" / "spec.json")
            d.nets["AC_L"] = []
            cfgmod.apply([d], cfg)
            self.assertEqual((d.hv_nets["AC_L"]["v"], d.rail_current["+3V3"]), (230.0, 0.5))

    def test_impedance(self):
        z = calc.z_microstrip(0.35, 0.2, 4.3)
        self.assertTrue(45 < z < 55, z)
        w, zz = calc.solve_width(90, 0.2, 4.3, gap=0.15)
        self.assertAlmostEqual(zz, 90, delta=0.5)
        self.assertTrue(0.1 < w < 0.5)

    def test_custom_fab_profile(self):
        from hwtool import fab
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "acme_4l.json").write_text(json.dumps({"min_track": 0.075, "min_drill": 0.15}),
                                                   encoding="utf-8")
            (Path(td) / "_template.json").write_text("{}", encoding="utf-8")
            os.environ["HWTOOL_FAB_DIR"] = td
            try:
                p = fab.get_profile("acme_4l")
                self.assertEqual((p["min_track"], p["min_drill"], p["min_annular"]), (0.075, 0.15, 0.13))
                self.assertNotIn("_template", fab.all_profiles())
            finally:
                del os.environ["HWTOOL_FAB_DIR"]

    def test_pin_aliases_are_strict(self):
        from hwtool.parts import _alias
        for a, b in (("3V3", "VDD"), ("GND", "GND1"), ("TXD", "TXD0"), ("SDA", "I2CSDA"), ("EP", "GND")):
            self.assertTrue(_alias(a, b), (a, b))
        for a, b in (("IO0", "IO2"), ("IO1", "IO12"), ("PA1", "PA10"), ("VIN", "VOUT"), ("TXD", "RXD")):
            self.assertFalse(_alias(a, b), (a, b))

    def test_parts_library_checks_and_part_expansion(self):
        from hwtool.checks import parts as parts_chk
        from hwtool.gen.spec import spec_to_design
        with tempfile.TemporaryDirectory() as td:
            lib = Path(td) / "lib.json"
            lib.write_text(json.dumps({"parts": [
                {"mpn": "AMS1117-3.3", "footprint": "Package_TO_SOT_SMD:SOT-223-3_TabPin2", "status": "approved",
                 "verified_by": "QA", "pins": {"1": "GND", "2": "VOUT", "3": "VIN"}},
                {"mpn": "BADPART", "status": "banned", "notes": "field failures"}]}), encoding="utf-8")
            spec = {"project": "t", "parts_library": str(lib), "components": [
                {"ref": "U1", "part": "AMS1117-3.3", "pins": {"1": "GND", "2": "+3V3", "3": "+5V"}},
                {"ref": "U2", "value": "AMS1117-3.3", "footprint": "Package_TO_SOT_SMD:SOT-223-3_TabPin2",
                 "pins": [{"num": "1", "name": "VIN", "net": "+5V"}, {"num": "2", "name": "VOUT", "net": "+3V3"},
                          {"num": "3", "name": "GND", "net": "GND"}]},
                {"ref": "U3", "value": "BADPART", "pins": {"1": "GND", "2": "+3V3"}}]}
            d, errors = spec_to_design(spec, Path(td) / "spec.json")
            self.assertEqual(errors, [])
            self.assertEqual((d.components["U1"].footprint, d.components["U1"].pins["3"].name),
                             ("Package_TO_SOT_SMD:SOT-223-3_TabPin2", "VIN"))
            f = parts_chk.run([d], {"parts_library": str(lib)})
            self.assertIn("B011", ids(f))
            mism = [x for x in f if x.id == "B013"]
            self.assertEqual([x.refs for x in mism], [["U2"]])   # U2 has VIN/GND swapped, U1 is correct

    def test_power_flags_do_not_merge_rails(self):
        _, d, _ = load_spec(EX / "esp32_sensor" / "spec.json")
        with tempfile.TemporaryDirectory() as td:
            sch = Path(td) / "t.kicad_sch"
            write_kicad_sch(d, sch)
            self.assertIn("PWR_FLAG", sch.read_text(encoding="utf-8"))
            back = load(sch, use_cli=False)
            self.assertNotIn("PWR_FLAG", back.nets)
            self.assertEqual(netsets(back), netsets(d))

    def test_kicad_erc_on_generated_schematic(self):
        from hwtool.parsers.kicad import find_kicad_cli
        from hwtool import verify
        if not find_kicad_cli():
            self.skipTest("KiCad (kicad-cli) not installed")
        _, d, _ = load_spec(EX / "esp32_sensor" / "spec.json")
        with tempfile.TemporaryDirectory() as td:
            sch = Path(td) / "esp32_sensor.kicad_sch"
            write_kicad_sch(d, sch)
            results = verify.run([sch])
            errors = [i for _, _, items in results for i in items if i[0] == "error"]
            self.assertEqual(errors, [], errors[:10])


class TestReviewWorkflow(unittest.TestCase):
    def test_diff_reports_real_changes_only(self):
        import copy
        from hwtool.diff import compare
        from hwtool.gen.spec import spec_to_design
        spec = json.loads((EX / "esp32_sensor" / "spec.json").read_text(encoding="utf-8"))
        same = compare(load(EX / "esp32_sensor" / "spec.json"),
                       load(EX / "esp32_sensor" / "output" / "esp32_sensor.kicad_sch"))
        self.assertTrue(same.empty(), same)                       # spec vs its own schematic: identical
        new = copy.deepcopy(spec)
        for c in new["components"]:
            if c["ref"] == "R5":
                c["value"] = "680"
            if c["ref"] == "U1":
                for p in c["pins"]:
                    if p["num"] == "26":
                        p["net"] = "LED"
        new["components"].append({"ref": "C9", "value": "100nF", "nets": ["+3V3", "GND"]})
        df = compare(spec_to_design(spec)[0], spec_to_design(new)[0])
        self.assertEqual(df.added, ["C9"])
        self.assertIn(("R5", "value", "1k", "680"), df.changed)
        self.assertIn(("U1.26", "(not connected)", "LED"), df.pin_moves)

    def test_redline_pdf_marks_findings(self):
        from hwtool import redline
        with tempfile.TemporaryDirectory() as td:
            out, n, drawn = redline.make([str(EX / "mini_pcb" / "mini.kicad_pcb")], Path(td) / "r.pdf")
            data = Path(out).read_bytes()
            self.assertGreater(n, 3)
            self.assertEqual(drawn, 1)
            self.assertGreaterEqual(data.count(b"/Type /Page "), 5)   # 4 layout pages + findings

    def test_datasheet_pinmap_verification(self):
        from hwtool import libsym
        from hwtool.gen.spec import spec_to_design
        spec = {"project": "t", "components": [{"ref": "U1", "value": "AP2114H-3.3", "pins": [
            {"num": "1", "name": "GND", "net": "GND"}, {"num": "2", "name": "VOUT", "net": "+3V3"},
            {"num": "3", "name": "VIN", "net": "+5V"}]}, {"ref": "U2", "value": "AP2114H-3.3", "pins": [
                {"num": "1", "name": "VIN", "net": "+5V"}, {"num": "2", "name": "GND", "net": "GND"},
                {"num": "3", "name": "VOUT", "net": "+3V3"}]}]}
        d = spec_to_design(spec)[0]
        rows = {r[0]: r for r in libsym.verify(d, online=False, pinmap=ROOT / "datasheets" / "pinmaps")}
        self.assertEqual(rows["U1"][2], "ok")
        self.assertEqual(rows["U2"][2], "mismatch")              # HA-variant pinout on an H part: caught

    def test_hv_aware_placement_and_mounting_holes(self):
        from hwtool.gen.kicad_pcb import write_kicad_pcb
        from hwtool import config as cfgmod
        from hwtool.checks import hv
        from hwtool.checks.extra import pcb_checks
        spec = json.loads((ROOT / "designs" / "esp32_relay" / "spec.json").read_text(encoding="utf-8")) \
            if (ROOT / "designs" / "esp32_relay" / "spec.json").exists() else None
        if spec is None:
            self.skipTest("relay design not present")
        from hwtool.gen.spec import spec_to_design
        d = spec_to_design(spec)[0]
        cfg = {"hv_nets": {"RLY*_COM": {"v": 250, "insulation": "reinforced"},
                           "RLY*_NO": {"v": 250, "insulation": "reinforced"},
                           "RLY*_NC": {"v": 250, "insulation": "reinforced"}}}
        cfgmod.apply([d], cfg)
        with tempfile.TemporaryDirectory() as td:
            rep = write_kicad_pcb(d, Path(td) / "b.kicad_pcb", download=False)
            self.assertIn("hv", rep)
            b = load(Path(td) / "b.kicad_pcb")
            cfgmod.apply([b], cfg)
            self.assertEqual(hv.run(b), [])                       # no creepage violations from the placer
            self.assertNotIn("P030", {f.id for f in pcb_checks(b) if "H" in "".join(f.refs)})

    def test_altium_pdf_and_reports(self):
        from hwtool import altium_pdf, altium_reports
        with tempfile.TemporaryDirectory() as td:
            out = altium_pdf.to_pdf(EX / "altium_demo" / "demo.PrjPcb", Path(td) / "a.pdf")
            self.assertGreaterEqual(Path(out).read_bytes().count(b"/Type /Page "), 5)  # sheet + layout set
            rep = Path(td) / "Design Rule Check - demo.html"
            rep.write_text("<html><h1>Design Rule Verification Report</h1><table><tr><td>Rule Violations</td>"
                           "<td>Count</td></tr><tr><td>Clearance Constraint (Gap=0.2mm) (All),(All)</td><td>3</td>"
                           "</tr><tr><td>Silk To Silk (Clearance=0.254mm) (All),(All)</td><td>2</td></tr>"
                           "<tr><td>Hole Size Constraint (Min=0.3mm)</td><td>0</td></tr></table></html>",
                           encoding="utf-8")
            msg = Path(td) / "messages.txt"
            msg.write_text("[Error] demo.SchDoc Compiler Net NetR2_1 has only one pin (Pin R2-1)\n"
                           "[Warning] demo.SchDoc Compiler Unconnected Pin U1-4 VDD2\n", encoding="utf-8")
            f = altium_reports.parse(rep) + altium_reports.parse(msg)
            self.assertEqual(sorted((x.id, x.severity) for x in f),
                             [("A001", "error"), ("A001", "warning"), ("A002", "error"), ("A002", "warning")])
            self.assertEqual(len(altium_reports.find([td])), 2)

    def test_dashboard(self):
        from hwtool import dashboard
        with tempfile.TemporaryDirectory() as td:
            d1 = Path(td) / "clean"
            d1.mkdir()
            (d1 / "spec.json").write_text((EX / "esp32_sensor" / "spec.json").read_text(encoding="utf-8"),
                                          encoding="utf-8")
            rows, bench = dashboard.build(td, ROOT / "bench")
            self.assertEqual([(r["name"], r["status"]) for r in rows], [("clean", "PASS")])
            self.assertEqual(bench[0], bench[1])                    # benchmark: everything detected
            self.assertIn("clean", dashboard.to_markdown(rows, bench))


class TestRequirements(unittest.TestCase):
    """Stage 0 requirements, traceability and the bring-up test plan (hwtool/reqs.py)."""

    def _design(self, td, reqs_data):
        d = Path(td) / "demo"
        d.mkdir()
        (d / "spec.json").write_text((EX / "esp32_sensor" / "spec.json").read_text(encoding="utf-8"), encoding="utf-8")
        if reqs_data is not None:
            (d / "requirements.json").write_text(json.dumps(reqs_data), encoding="utf-8")
        return d

    GOOD = {"project": "demo", "approved_by": "A. Engineer", "approved_date": "2026-12-09",
            "requirements": [
                {"id": "R-01", "priority": "must", "text": "Runs from USB", "target": "5 V USB-C, 500 mA",
                 "implemented_by": ["U2"], "nets": ["+3V3"], "verify": "test", "tests": ["T-01"], "status": "met"},
                {"id": "R-02", "priority": "should", "text": "Low idle current", "target": "< 50 mA",
                 "implemented_by": ["U1"], "verify": "analysis", "evidence": "design_notes.md power budget",
                 "status": "designed"}],
            "tests": [{"id": "T-01", "stage": "power", "title": "USB power", "steps": ["Plug USB"],
                       "expect": "+3V3 = 3.3 V +-5 %"}]}

    def test_clean_file_has_no_problems(self):
        from hwtool import reqs
        with tempfile.TemporaryDirectory() as td:
            d = self._design(td, self.GOOD)
            data, design = reqs.load(d)
            self.assertEqual(reqs.check(data, design), [])
            md = reqs.trace_markdown(data, [], d / "requirements.json")
            self.assertIn("| R-01 | must | Runs from USB", md)
            self.assertIn("T-01 USB power", md)
            self.assertNotIn(str(td), md)                       # reports never carry absolute paths

    def test_problems_found(self):
        from hwtool import reqs
        bad = json.loads(json.dumps(self.GOOD))
        bad["approved_by"] = ""
        bad["requirements"][0].update(implemented_by=["U99"], nets=["NO_SUCH"], tests=["T-09"])
        bad["requirements"][1].update(verify="guess", status="not_met")
        bad["requirements"].append(dict(bad["requirements"][1], id="R-01"))
        with tempfile.TemporaryDirectory() as td:
            data, design = reqs.load(self._design(td, bad))
            msgs = [(lv, i, m) for lv, i, m in reqs.check(data, design)]
        text = " / ".join(m for _lv, _i, m in msgs)
        for expect in ("not approved", "parts not in the spec: U99", "nets not in the spec: NO_SUCH",
                       "test T-09 is not defined", "verify must be one of", "duplicate requirement id",
                       "requirement not met"):
            self.assertIn(expect, text)
        self.assertIn(("info", "T-01", "test is not linked to any requirement"), msgs)

    def test_init_and_cli(self):
        from hwtool.cli import main
        with tempfile.TemporaryDirectory() as td:
            d = self._design(td, None)
            self.assertEqual(main(["reqs", "init", str(d)]), 0)
            data = json.loads((d / "requirements.json").read_text(encoding="utf-8"))
            self.assertEqual(data["project"], "esp32_sensor")
            self.assertEqual(main(["reqs", "check", str(d)]), 0)  # template: warnings only
            self.assertTrue((d / "traceability.md").exists())
            (d / "requirements.json").write_text(json.dumps(self.GOOD), encoding="utf-8")
            self.assertEqual(main(["testplan", str(d)]), 0)
            plan = (d / "bringup_test_plan.md").read_text(encoding="utf-8")
        self.assertIn("| 2.", plan)
        self.assertIn("+3V3 | U2 |", plan)                      # rail, the regulator that makes it
        self.assertIn("3.3 V", plan)
        self.assertIn("### T-01 USB power", plan)
        self.assertIn("Proves: R-01", plan)
        self.assertIn("Requirement sign-off", plan)

    def test_dashboard_shows_requirements(self):
        from hwtool import dashboard
        with tempfile.TemporaryDirectory() as td:
            self._design(td, self.GOOD)
            rows, _ = dashboard.build(td)
            self.assertEqual(rows[0]["reqs"], "1/2 met")
            self.assertIn("1/2 met", dashboard.to_markdown(rows, None))


class TestKnowledge(unittest.TestCase):
    def test_kb_lint_clean(self):
        from hwtool import kb
        self.assertEqual(kb.lint(ROOT / "knowledge"), [], "every knowledge rule needs a source")

    def test_kb_lint_catches_unsourced_rule(self):
        from hwtool import kb
        with tempfile.TemporaryDirectory() as t:
            Path(t, "x.md").write_text('<!-- kb {"topic": "x", "applies_to": "X", "sources": [{"id": "A", '
                                       '"title": "t", "url": "u", "retrieved": "2026-01-01", "verified": false}]} -->\n'
                                       "- [S] no source here\n- [S] claims verified (src: A)\n", encoding="utf-8")
            msgs = " ".join(m for _, m in kb.lint(t))
            self.assertIn("without (src", msgs)
            self.assertIn("(unverified)", msgs)

    def test_kb_for_design_and_lessons(self):
        from hwtool import kb
        from hwtool.gen.spec import load_spec
        d = load_spec(ROOT / "designs" / "esp32_relay" / "spec.json")[1]
        names = {t.path.name for t, _ in kb.for_design(d, ROOT / "knowledge")}
        self.assertTrue({"esp32-module.md", "ap63205-buck.md", "ap2114-ldo.md", "rs485-interface.md"} <= names)
        with tempfile.TemporaryDirectory() as t:
            for f in (ROOT / "knowledge").glob("*.md"):
                Path(t, f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
            sid = kb.add_lesson("CH340C TX swapped", "esp32_relay rev A", "no boot log", "TXD to TXD",
                                "cross TXD/RXD", ["CH340C"], folder=t)
            self.assertTrue(sid.startswith("lesson-"))
            self.assertEqual(kb.lint(t), [])
            hit = [rules for tp, rules in kb.for_design(d, t) if tp.path.stem == "lessons"]
            self.assertTrue(hit and "CH340C TX swapped" in hit[0][0]["text"])


class TestBlocks(unittest.TestCase):
    def test_extract_and_add_renumbers(self):
        from hwtool import blocks
        with tempfile.TemporaryDirectory() as t:
            out, b = blocks.extract(ROOT / "designs" / "esp32_relay" / "spec.json", "rs485",
                                    block_title="RS-485 Interface (THVD1410DR)", folder=t)
            self.assertEqual(b["status"], "draft")
            self.assertIn("RS485_TX", b["ports"])
            spec = Path(t, "spec.json")
            spec.write_text((ROOT / "hwtool" / "data" / "example_spec.json").read_text(encoding="utf-8"),
                            encoding="utf-8")
            before = {c["ref"] for c in json.loads(spec.read_text(encoding="utf-8"))["components"]}
            added, _ = blocks.add("rs485", spec, {"RS485_TX": "UART1_TX"}, folder=t)
            after = json.loads(spec.read_text(encoding="utf-8"))["components"]
            self.assertFalse(set(added) & before)
            self.assertEqual(len({c["ref"] for c in after}), len(after), "refs must stay unique")
            nets = {n for c in after if c["ref"] in added for n in blocks._nets_of(c)}
            self.assertIn("UART1_TX", nets)
            self.assertNotIn("RS485_TX", nets)
            proven = blocks.prove("rs485", "esp32_relay", "A", "tester", folder=t)
            self.assertEqual(proven["status"], "proven")

    def test_seed_blocks_are_drafts(self):
        from hwtool import blocks
        bl = blocks.list_blocks(ROOT / "blocks")
        self.assertTrue(bl)
        for b in bl:
            if b["status"] == "proven":
                self.assertTrue(b["proven_on"], f"{b['name']} is proven without a board record")


class TestAntenna(unittest.TestCase):
    def test_p040_and_generator(self):
        from hwtool.checks.extra import antenna_edge
        from hwtool.gen.spec import load_spec
        from hwtool.gen.kicad_pcb import write_kicad_pcb
        d = load_spec(ROOT / "designs" / "esp32_relay" / "spec.json")[1]
        with tempfile.TemporaryDirectory() as t:
            try:
                rep = write_kicad_pcb(d, Path(t, "b.kicad_pcb"))
            except Exception as e:  # noqa: BLE001 - footprints need KiCad or a network download
                self.skipTest(f"footprints unavailable: {e}")
            if rep.get("placeholders"):
                self.skipTest("footprints unavailable")
            b = load(str(Path(t, "b.kicad_pcb")))
            self.assertEqual([f.id for f in antenna_edge(b)], [])
            self.assertIn("U4", rep.get("antenna", []))
            for c in b.pads:
                if c.ref == "U4":
                    c.y += 25  # push the module into the middle of the board
            self.assertEqual([f.id for f in antenna_edge(b)], ["P040"])


class TestPackaging(unittest.TestCase):
    def test_plugin_is_up_to_date(self):
        sys.path.insert(0, str(ROOT / "tools"))
        import build_plugin
        diffs = build_plugin.stale(ROOT / "plugin")
        self.assertEqual(diffs, [], "plugin/ is out of date: run  python tools/build_plugin.py")

    def test_packaged_example_matches_examples(self):
        self.assertEqual(json.loads((ROOT / "hwtool" / "data" / "example_spec.json").read_text(encoding="utf-8")),
                         json.loads((EX / "esp32_sensor" / "spec.json").read_text(encoding="utf-8")))

    def test_launchers_run_from_any_folder(self):
        import subprocess
        from hwtool import __version__
        for launcher in (ROOT / "hw.py", ROOT / "plugin" / "hw.py"):
            r = subprocess.run([sys.executable, str(launcher), "--version"], capture_output=True, text=True,
                               cwd=tempfile.gettempdir())
            self.assertEqual(r.stdout.strip(), f"hwtool {__version__}", (launcher, r.stderr))

    def test_engine_note_in_every_agent_and_skill(self):
        files = list((ROOT / ".claude" / "agents").glob("*.md")) + list((ROOT / ".claude" / "skills").glob("*/SKILL.md"))
        for f in files:
            text = f.read_text(encoding="utf-8")
            self.assertIn("<!-- engine -->", text, f)
            self.assertNotIn("python -m hwtool", text, f)

    def test_rules_reference_is_up_to_date(self):
        sys.path.insert(0, str(ROOT / "tools"))
        import gen_rules_doc
        self.assertEqual((ROOT / "docs" / "RULES.md").read_text(encoding="utf-8"), gen_rules_doc.build(),
                         "docs/RULES.md is out of date: run  python tools/gen_rules_doc.py")
        documented = set(gen_rules_doc.collect())
        for rid in ("S001", "S002", "P001", "X001", "B001"):
            self.assertIn(rid, documented)


class TestReferenceExamples(unittest.TestCase):
    REFERENCE = ("rp2040_minimal", "stm32f103_usb", "lipo_charger_mcp73831", "esp32s3_usb", "can_rs485_node")

    def test_every_reference_design_is_clean_and_matches_its_script(self):
        import subprocess
        for name in self.REFERENCE:
            with self.subTest(name):
                spec = EX / name / "spec.json"
                _, d, errors = load_spec(spec)
                self.assertEqual(errors, [])
                fs = run_checks(d, FAB)
                self.assertEqual([f.title for f in fs if f.severity in ("error", "warning")], [])
                with tempfile.TemporaryDirectory() as td:   # spec.json is what make_spec.py writes
                    out = Path(td) / "spec.json"
                    r = subprocess.run([sys.executable, str(EX / name / "make_spec.py"), str(out)],
                                       capture_output=True, text=True)
                    if r.returncode != 0 and "not found" in r.stdout + r.stderr:
                        self.skipTest("KiCad symbol library not available offline")
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertEqual(json.loads(out.read_text(encoding="utf-8")),
                                     json.loads(spec.read_text(encoding="utf-8")))

    def test_rp2040_minimal_is_clean(self):
        _, d, errors = load_spec(EX / "rp2040_minimal" / "spec.json")
        self.assertEqual(errors, [])
        fs = run_checks(d, FAB)
        self.assertEqual(ids(fs, "error"), set(), [f.title for f in fs if f.severity == "error"])
        self.assertEqual(ids(fs, "warning"), set(), [f.title for f in fs if f.severity == "warning"])
        rp = d.components["U1"]
        self.assertEqual(rp.pins["57"].net, "GND")          # exposed pad
        self.assertEqual(rp.pins["45"].net, "+1V1")         # VREG_VOUT feeds DVDD
        self.assertEqual({rp.pins[n].net for n in ("23", "50")}, {"+1V1"})


class TestFabProfiles(unittest.TestCase):
    def test_packaged_profiles_load_with_source(self):
        from hwtool.fab import all_profiles
        profiles = all_profiles()
        for name in ("oshpark_2layer", "oshpark_4layer", "eurocircuits_6B"):
            self.assertIn(name, profiles)
            p = get_profile(name)
            self.assertTrue(p["source_url"].startswith("https://"), name)
            for k in ("min_track", "min_clearance", "min_drill", "min_annular", "edge_clearance"):
                self.assertGreater(p[k], 0, (name, k))


class TestReportPaths(unittest.TestCase):
    """Reports get committed and shared: they must not contain the user's absolute folder paths."""

    def test_display_path_is_relative_or_bare_name(self):
        from hwtool.report import display_path
        inside = Path.cwd() / "designs" / "x" / "x.kicad_sch"
        self.assertEqual(display_path(str(inside)), "designs/x/x.kicad_sch")
        outside = Path(tempfile.gettempdir()).resolve().anchor + "Somebody/Company Ltd/board.kicad_pcb"
        if not str(Path(outside).resolve()).startswith(str(Path.cwd().resolve())):
            self.assertEqual(display_path(outside), "board.kicad_pcb")

    def test_review_report_has_no_absolute_paths(self):
        from hwtool.report import to_markdown
        d = load(str(EX / "bad_stm32" / "bad_stm32_protel.NET"))
        old = os.getcwd()
        try:
            os.chdir(tempfile.gettempdir())
            md = to_markdown([d], run_checks(d, FAB), FAB)
        finally:
            os.chdir(old)
        self.assertNotIn(str(ROOT), md)
        self.assertNotIn(str(EX), md)
        self.assertIn("bad_stm32_protel.NET", md)

    def test_json_report_has_no_absolute_paths(self):
        from hwtool.report import to_json
        d = load(str(EX / "bad_stm32" / "bad_stm32_protel.NET"))
        fab = get_profile("oshpark_2layer")
        old = os.getcwd()
        try:
            os.chdir(tempfile.gettempdir())
            text = to_json([d], run_checks(d, fab), fab)
        finally:
            os.chdir(old)
        self.assertNotIn(str(ROOT).replace("\\", "\\\\"), text)
        self.assertNotIn(str(ROOT), json.loads(text)["fab"]["source"])
        self.assertNotIn(str(ROOT), json.loads(text)["sources"][0]["source"])


if __name__ == "__main__":
    unittest.main()
