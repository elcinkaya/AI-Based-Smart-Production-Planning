"""
main.py - Console application of Mini Project 6 (Turkish menu).

Menu (plan Section 5, Kişi C):
1. Prepare the input data (run the MP5 pipeline; asks before regenerating
   existing files)
2. Build the figures and run the standards check (lint)
3. Build the dashboard page (output/dashboard.html)
4. Export the chart files (HTML and JSON) and the lint report
5. Run the whole pipeline (1 -> 4)
6. Show the chart catalogue (chart_id, type, title, source)
7. Exit

Menu choices are collected with MP1 ``get_number`` (production_records
copy).  print / input are used only in this file.
Run from the project folder:  python main.py

Author: Kişi C
Mini Project: 06 - Production Dashboard Lite with Plotly
"""
from __future__ import annotations

import os
import sys

from factory_model.serialization import load_factory_json
from production_dashboard.chart_catalog import CHART_SPECS
from production_dashboard.dashboard import build_dashboard_html, save_dashboard
from production_dashboard.data_access import MP5_INPUT_FILES, prepare_input_data
from production_dashboard.export import (
    CHARTS_HTML_DIRNAME,
    CHARTS_JSON_DIRNAME,
    DASHBOARD_FILENAME,
    FACTORY_FILENAME,
    LINT_REPORT_FILENAME,
    build_dashboard_state,
    export_figures_html,
    export_figures_json,
    format_lint_issues,
    run_dashboard_pipeline,
    save_lint_report,
)
from production_records.inputs import get_number

# ---------------------------------------------------------------------------
# Paths and menu
# ---------------------------------------------------------------------------

BASE_DIR: str = os.path.dirname(os.path.abspath(__file__))
DATA_DIR: str = os.path.join(BASE_DIR, "data")
OUTPUT_DIR: str = os.path.join(BASE_DIR, "output")

MENU_TEXT: str = """
==============================================
  PLOTLY İLE ÜRETİM DASHBOARD LITE (MP6)
==============================================
1. Girdi verisini hazırla (MP5 hattını çalıştır)
2. Grafikleri oluştur ve standart kontrolünden (lint) geçir
3. Dashboard sayfasını oluştur (output/dashboard.html)
4. Grafik dosyalarını (HTML ve JSON) dışa aktar
5. Tüm hattı çalıştır (1 -> 4)
6. Grafik kataloğunu göster
7. Çıkış
----------------------------------------------"""

#: Turkish names of the chart types (catalogue view).
CHART_TYPE_LABELS: dict[str, str] = {
    "line": "Çizgi",
    "bar": "Sütun",
    "grouped_bar": "Gruplanmış sütun",
    "histogram_bar": "Histogram (sütun)",
    "scatter": "Dağılım",
}


# ---------------------------------------------------------------------------
# Input helpers (MP1 get_number)
# ---------------------------------------------------------------------------

def ask_integer(prompt: str, min_value: int, max_value: int) -> int:
    """Read an integer between *min_value* and *max_value* with MP1 ``get_number``."""
    while True:
        value = get_number(prompt, min_value=min_value, max_value=max_value)
        if float(value).is_integer():
            return int(value)
        print(f"Hata: Lütfen {min_value} ile {max_value} arasında bir tam sayı giriniz.")


def ask_menu_choice() -> int:
    """Read a menu choice (1..7)."""
    return ask_integer("Seçiminiz (1-7): ", 1, 7)


def ask_yes_no(question: str) -> bool:
    """Ask a yes/no question as 1 = Evet, 2 = Hayır."""
    return ask_integer(f"{question} (1 = Evet, 2 = Hayır): ", 1, 2) == 1


# ---------------------------------------------------------------------------
# Menu actions
# ---------------------------------------------------------------------------

def load_factory(data_dir: str = DATA_DIR) -> dict:
    """Load the MP2 sample factory from *data_dir*."""
    return load_factory_json(os.path.join(data_dir, FACTORY_FILENAME))


def prepare_data(data_dir: str = DATA_DIR) -> dict:
    """Option 1: make sure the MP5 files exist (asks before regenerating)."""
    factory = load_factory(data_dir)
    missing = [name for name in MP5_INPUT_FILES if not os.path.isfile(os.path.join(data_dir, name))]
    force = False
    if not missing:
        force = ask_yes_no("MP5 çıktı dosyaları zaten mevcut. Yeniden üretilsin mi?")
    else:
        print(f"Eksik MP5 dosyaları: {', '.join(missing)}. MP5 hattı çalıştırılıyor...")
    paths = prepare_input_data(data_dir, factory, force=force)
    action = "üretildi" if (force or missing) else "mevcut dosyalar kullanılacak"
    print(f"Girdi verisi hazır ({action}); {len(paths)} MP5 dosyası:")
    for name, path in paths.items():
        print(f"  {name:<24} {path}")
    return paths


def print_lint_results(lint_results: dict) -> None:
    """Print the lint result of every chart."""
    print("Standart kontrolü (lint) sonuçları:")
    for chart_id, issues in lint_results.items():
        text = "temiz" if not issues else ", ".join(issues)
        print(f"  {chart_id:<30} {text}")


def build_and_lint(data_dir: str = DATA_DIR) -> dict:
    """Option 2: build the six figures and run lint_figure on each."""
    state = build_dashboard_state(data_dir)
    summary = state["data"]["summary"]
    print(
        f"{len(state['figures'])} grafik oluşturuldu "
        f"({summary['record_count']} temiz kayıt, {summary['date_from']} – {summary['date_to']})."
    )
    print_lint_results(state["lint"])
    if any(state["lint"].values()):
        print("Uyarı: Standart dışı grafikler var; dosya yazılmayacak.")
    return state


def _require_clean(state: dict) -> None:
    """Raise ValueError if the state has a lint issue (nothing must be written)."""
    if any(state["lint"].values()):
        raise ValueError(
            "Standart kontrolü (lint) başarısız; dosya yazılmadı. Sorunlar: "
            + format_lint_issues(state["lint"])
        )


def create_dashboard(state: dict, out_dir: str = OUTPUT_DIR) -> str:
    """Option 3: write output/dashboard.html from the built figures."""
    _require_clean(state)
    html = build_dashboard_html(state["figures"], state["data"]["summary"], state["context"])
    path = os.path.join(out_dir, DASHBOARD_FILENAME)
    save_dashboard(path, html)
    size_mb = os.path.getsize(path) / (1024 * 1024)
    print(f"Dashboard sayfası kaydedildi: {path} ({size_mb:.2f} MB)")
    return path


def export_files(state: dict, out_dir: str = OUTPUT_DIR) -> list[str]:
    """Option 4: export charts/*.html, charts_json/*.json and lint_report.csv."""
    _require_clean(state)
    html_paths = export_figures_html(state["figures"], os.path.join(out_dir, CHARTS_HTML_DIRNAME))
    json_paths = export_figures_json(state["figures"], os.path.join(out_dir, CHARTS_JSON_DIRNAME))
    lint_path = os.path.join(out_dir, LINT_REPORT_FILENAME)
    save_lint_report(lint_path, state["lint"])
    paths = [*html_paths, *json_paths, lint_path]
    print(f"{len(html_paths)} HTML, {len(json_paths)} JSON dosyası ve lint raporu kaydedildi:")
    for path in paths:
        print(f"  {path}")
    return paths


def run_all(data_dir: str = DATA_DIR, out_dir: str = OUTPUT_DIR) -> dict:
    """Option 5: run the whole pipeline (prepare -> ... -> export)."""
    result = run_dashboard_pipeline(data_dir, out_dir)
    print_lint_results(result["lint"])
    print(f"Tüm hat tamamlandı; {len(result['paths'])} dosya yazıldı:")
    for path in result["paths"]:
        print(f"  {path}")
    return result


def print_catalog() -> None:
    """Option 6: print the chart catalogue (Section 3.2)."""
    print("Grafik kataloğu (dashboard sırası):")
    print(f"  {'#':<3}{'chart_id':<30}{'Tür':<20}{'Kaynak':<22}Başlık")
    for position, spec in enumerate(CHART_SPECS.values(), start=1):
        kind = CHART_TYPE_LABELS.get(spec.chart_type, spec.chart_type)
        marker = "" if spec.required else " (ek)"
        print(
            f"  {position:<3}{spec.chart_id:<30}{kind + marker:<20}{spec.source:<22}"
            f"{spec.title_template}"
        )


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

def main(data_dir: str = DATA_DIR, out_dir: str = OUTPUT_DIR) -> None:
    """Run the console menu until the user chooses to exit."""
    state: dict | None = None
    while True:
        print(MENU_TEXT)
        choice = ask_menu_choice()
        try:
            if choice == 1:
                prepare_data(data_dir)
                state = None
            elif choice == 2:
                state = build_and_lint(data_dir)
            elif choice == 3:
                if state is None:
                    print("Grafikler henüz oluşturulmadı; önce oluşturuluyor...")
                    state = build_and_lint(data_dir)
                create_dashboard(state, out_dir)
            elif choice == 4:
                if state is None:
                    print("Grafikler henüz oluşturulmadı; önce oluşturuluyor...")
                    state = build_and_lint(data_dir)
                export_files(state, out_dir)
            elif choice == 5:
                run_all(data_dir, out_dir)
                state = None
            elif choice == 6:
                print_catalog()
            elif choice == 7:
                print("Programdan çıkılıyor. İyi günler!")
                break
        except (ValueError, TypeError, OSError) as err:
            print(f"Hata: {err}")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nProgram kullanıcı tarafından sonlandırıldı.")
        sys.exit(0)
