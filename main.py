import json
import time
import csv
import argparse
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, Page
from axe_playwright_python.sync_playwright import Axe


class FlowStepError(RuntimeError):
    """Raised when a required interaction cannot be completed."""


class AccessibilityAuditor:
    def __init__(
        self,
        urls_file: str,
        results_dir: str,
        headless: bool = True,
        delay_min: float = 0.0,
        delay_max: float = 0.0,
    ):
        self.urls_file = urls_file
        self.results_dir = Path(results_dir)
        self.results_dir.mkdir(parents=True, exist_ok=True)
        self.headless = headless
        self.delay_min = delay_min
        self.delay_max = max(delay_min, delay_max)

        self.metrics_file = self.results_dir / "interaction_metrics.csv"
        self.axe_file = self.results_dir / "axe_violations.csv"
        self.errors_file = self.results_dir / "flow_errors.csv"

        self.axe = Axe()
        self.current_clicks = 0
        self.current_keystrokes = 0
        self.start_time = 0.0

        self.selectors_map = {
            "usp": {
                "admission_menu": "a[href='https://www5.usp.br/ensino/graduacao/']",
                "admission_url_fallback": "https://www5.usp.br/ensino/graduacao/",
                "current_edital": "a[href='https://www5.usp.br/ensino/graduacao/graduacao-ingresso-2023/'], a[href*='graduacao-ingresso-2026'], a:has-text('Ingresso 2026')",
                "edital_url_fallback": "https://www5.usp.br/ensino/graduacao/graduacao-ingresso-2023/",
                "final_resolution": "a[href='https://leginf.usp.br/resolucoes/resolucao-cog-no-8832-de-30-de-julho-de-2025/']",
                "resolution_url_fallback": "https://leginf.usp.br/resolucoes/resolucao-cog-no-8832-de-30-de-julho-de-2025/",
                "search_input": "input[name='request'], input[name='s'], input[name='q'], input[type='search'], #search-input-id",
                "search_button": "input[type='image'], button[type='submit'], input[type='submit']",
                "filter_dropdown": "",
                "filter_year": "",
                "first_result_details": "a[href*='func=full'], a.result-title, .result-item a"
            },
            "unicamp": {
                "admission_menu": "a[href='https://www.comvest.unicamp.br/formas-de-ingresso'], a:has-text('Ingresso')",
                "current_edital": "a[href*='/ingresso-2027/'], a:has-text('Ingresso 2027'), a:has-text('Vestibular 2027'), a:has-text('Comvest')",
                "search_input": "#PalavraChave, input[name='PalavraChave'], input[name='s'], input[name='busca'], input[name='q'], input[type='search']",
                "search_button": "button:has-text('Pesquisar'), button[type='submit'], input[type='submit']",
                "filter_dropdown": "",
                "filter_year": "",
                "first_result_details": "a[href*='/acervo/detalhe/'], .descricao-ficha-detalhe a.link-detalhe, .record-title a, .result-list-item a"
            },
            "ufmg": {
                "admission_menu": "a[href='https://www.ufmg.br/cursos/formas-de-ingresso/']",
                "current_edital": "a[href*='/cursos/formas-de-ingresso/ingresso-na-graduacao/'], a[href*='ingresso'], a:has-text('Sisu'), a:has-text('Vestibular')",
                "search_input": "textarea[placeholder*='busca'], textarea[placeholder*='Digite sua busca'], textarea, input[name='s'], input[name='q'], input[id*='search'], input[type='search']",
                "search_button": "button:has-text('Pesquisar'), button[type='submit'], .btn-search",
                "filter_dropdown": "",
                "filter_year": "",
                "first_result_details": "a[href*='/acervo/'], .title a, h3 a"
            },
            "ufrgs": {
                "admission_menu": "a[href*='/coperse/concurso-vestibular/'], a:has-text('Vestibular e Seleções')",
                "current_edital": "a:has-text('Edital e Inscrições'), a[href*='concurso-vestibular'], a:has-text('Edital'), a:has-text('Processo Seletivo')",
                "search_input": "input[name='s'], input[name='termo'], input[name='q'], input[type='search']",
                "search_button": "button.ebsco-search-box__search__button, button[type='submit'], input[type='submit']",
                "filter_dropdown": "",
                "filter_year": "",
                "first_result_details": "a[href*='research.ebsco.com'], a[href*='/content/'], table.resultados a, .item-title a"
            },
            "ufv": {
                "admission_menu": "a[href='https://www.ufv.br/graduacao/']",
                "current_edital": "a:has-text('Graduação'), a:has-text('Sisu')",
                "search_input": "textarea[placeholder*='Digite sua busca'], textarea, input[name='s'], input[name='pesquisa'], input[name='q'], input[type='search']",
                "search_button": "button:has-text('Pesquisar'), button[type='submit'], input[type='submit']",
                "filter_dropdown": "",
                "filter_year": "",
                "first_result_details": "a[href*='/acervo/'], a.titulolista, .book-title"
            }
        }

        self._initialize_logs()

    def _initialize_logs(self):
        with open(self.metrics_file, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(
                ["university", "flow", "duration_seconds", "clicks", "keystrokes"]
            )

        with open(self.axe_file, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(
                [
                    "university",
                    "flow",
                    "step",
                    "violation_id",
                    "impact",
                    "description",
                ]
            )

        with open(self.errors_file, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(
                ["university", "flow", "step", "error_type", "error"]
            )

    def _load_urls(self) -> dict:
        with open(self.urls_file, "r", encoding="utf-8") as f:
            return json.load(f)

    def _human_delay(self):
        if self.delay_max:
            time.sleep(self.delay_min)

    def _record_error(
        self, university: str, flow: str, step: str, error: Exception
    ):
        with open(self.errors_file, "a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(
                [university, flow, step, type(error).__name__, str(error)]
            )

    def _wait_for_navigation(self, page: Page):
        try:
            page.wait_for_load_state("domcontentloaded", timeout=15000)
        except Exception:
            # Some portals update content without a full navigation.
            page.wait_for_timeout(500)
        page.wait_for_timeout(1500)

    def _reset_metrics(self):
        self.current_clicks = 0
        self.current_keystrokes = 0
        self.start_time = time.time()

    def type_text(self, page: Page, selector: str, text: str):
        self._human_delay()
        locator_group = page.locator(selector)
        try:
            locator_group.first.wait_for(state="attached", timeout=10000)
        except Exception:
            raise FlowStepError(f"Input selector not found: {selector}")
        candidates = locator_group.all()
        locator = next(
            (candidate for candidate in candidates
             if candidate.is_visible() and candidate.is_enabled()),
            None,
        )
        if locator is None:
            locator = next(
                (candidate for candidate in candidates if candidate.is_enabled()),
                None,
            )
        if locator is None:
            raise FlowStepError(f"Input selector not found: {selector}")
        try:
            locator.fill(text, timeout=10000, force=True)
        except Exception as error:
            raise FlowStepError(
                f"Unable to fill selector {selector!r}: {error}"
            ) from error
        self.current_keystrokes += len(text)

    def save_performance_metrics(self, university: str, flow: str):
        duration = round(time.time() - self.start_time, 2)
        with open(self.metrics_file, "a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(
                [
                    university,
                    flow,
                    duration,
                    self.current_clicks,
                    self.current_keystrokes,
                ]
            )

    def click_element(
        self,
        page: Page,
        selector: str,
        timeout_ms: int = 5000,
        required: bool = True,
    ):
        self._human_delay()
        locator_group = page.locator(selector)
        try:
            locator_group.first.wait_for(state="attached", timeout=5000)
        except Exception:
            if required:
                raise FlowStepError(f"Selector not found: {selector}")
            return False
        candidates = locator_group.all()
        locator = next(
            (candidate for candidate in candidates
             if candidate.is_visible() and candidate.is_enabled()),
            None,
        )
        if locator is None:
            locator = next(
                (candidate for candidate in candidates if candidate.is_enabled()),
                None,
            )
        if locator is None:
            if required:
                raise FlowStepError(f"Selector not found: {selector}")
            return False
        try:
            locator.click(timeout=timeout_ms, force=not locator.is_visible())
        except Exception as error:
            try:
                locator.evaluate("node => node.click()")
            except Exception as js_error:
                raise FlowStepError(
                    f"Unable to click selector {selector!r}: {error}"
                ) from js_error
        self.current_clicks += 1
        return True

    def select_year(self, page: Page, selector: str, option_selector: str):
        self._human_delay()
        candidates = page.locator(selector).all()
        dropdown = next(
            (candidate for candidate in candidates
             if candidate.is_visible() and candidate.is_enabled()),
            None,
        )
        if dropdown is None:
            dropdown = next(
                (candidate for candidate in candidates if candidate.is_enabled()),
                None,
            )
        if dropdown is None:
            raise FlowStepError(f"Filter selector not found: {selector}")
        tag_name = dropdown.evaluate("(node) => node.tagName.toLowerCase()")
        if tag_name == "select":
            try:
                dropdown.select_option(value="2025")
            except Exception as error:
                try:
                    dropdown.select_option(label="2025")
                except Exception as label_error:
                    raise FlowStepError(
                        f"Unable to select year in {selector!r}: {label_error}"
                    ) from label_error
            self.current_clicks += 1
        else:
            self.click_element(page, selector)
            self.click_element(page, option_selector)

    def execute_candidate_flow(self, page: Page, university: str, url: str, selectors: dict):
        print(f"[{university}] Starting candidate flow...")
        self._reset_metrics()
        
        step = "homepage"
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            self._wait_for_navigation(page)
            self.run_axe_audit(page, university, "candidate_flow", step)
            
            step = "admission_page"
            try:
                self.click_element(page, selectors["admission_menu"])
            except FlowStepError:
                admission_url = selectors.get("admission_url_fallback")
                if university != "usp" or not admission_url:
                    raise
                page.goto(admission_url, wait_until="domcontentloaded", timeout=60000)
                self.current_clicks += 1
            self._wait_for_navigation(page)
            self.run_axe_audit(page, university, "candidate_flow", step)
            
            step = "edital_page"
            try:
                self.click_element(page, selectors["current_edital"])
            except FlowStepError:
                edital_url = selectors.get("edital_url_fallback")
                if university != "usp" or not edital_url:
                    raise
                page.goto(edital_url, wait_until="domcontentloaded", timeout=60000)
                self.current_clicks += 1
            self._wait_for_navigation(page)
            self.run_axe_audit(page, university, "candidate_flow", step)

            if university == "usp" and selectors.get("final_resolution"):
                step = "resolution_page"
                try:
                    self.click_element(page, selectors["final_resolution"])
                except FlowStepError:
                    resolution_url = selectors.get("resolution_url_fallback")
                    if not resolution_url:
                        raise
                    page.goto(
                        resolution_url,
                        wait_until="domcontentloaded",
                        timeout=60000,
                    )
                    self.current_clicks += 1
        except Exception as error:
            print(f"[{university}] Candidate flow failed at {step}: {error}")
            self._record_error(university, "candidate_flow", step, error)
            
        self.save_performance_metrics(university, "candidate_flow")

    def execute_researcher_flow(self, page: Page, university: str, url: str, selectors: dict):
        print(f"[{university}] Starting researcher flow...")
        self._reset_metrics()
        
        step = "library_home"
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            self._wait_for_navigation(page)
            self.run_axe_audit(page, university, "researcher_flow", step)
            
            step = "validation_error_state"
            self.click_element(
                page, selectors["search_button"], required=False
            )
            self.run_axe_audit(page, university, "researcher_flow", step)
            
            step = "search_form"
            self.type_text(page, selectors['search_input'], "Human-Computer Interaction")
            if selectors.get("filter_dropdown"):
                self.select_year(
                    page, selectors["filter_dropdown"], selectors["filter_year"]
                )
            
            # Using keyboard Enter is far more reliable on legacy search forms than clicking buttons
            page.keyboard.press("Enter")
            self.current_keystrokes += 1
            
            self._wait_for_navigation(page)
            step = "search_results"
            self.run_axe_audit(page, university, "researcher_flow", "search_results")
            
            step = "book_details"
            if university == "ufrgs":
                pages_before_click = set(page.context.pages)
                self.click_element(page, selectors["first_result_details"])
                page.wait_for_timeout(1000)
                new_pages = [
                    candidate
                    for candidate in page.context.pages
                    if candidate not in pages_before_click
                ]
                if new_pages:
                    page = new_pages[-1]
            else:
                self.click_element(page, selectors["first_result_details"])
            self._wait_for_navigation(page)
            self.run_axe_audit(page, university, "researcher_flow", step)
        except Exception as error:
            print(f"[{university}] Researcher flow failed at {step}: {error}")
            self._record_error(university, "researcher_flow", step, error)
            
        self.save_performance_metrics(university, "researcher_flow")

    def run_axe_audit(self, page: Page, university: str, flow: str, step: str):
        try:
            results = self.axe.run(page)
            violations = results.response.get("violations", [])
            
            with open(self.axe_file, 'a', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                for violation in violations:
                    writer.writerow([
                        university, 
                        flow, 
                        step, 
                        violation.get("id"), 
                        violation.get("impact"), 
                        violation.get("description")
                    ])
        except Exception as error:
            if "Execution context was destroyed" in str(error):
                page.wait_for_timeout(1000)
                try:
                    results = self.axe.run(page)
                    violations = results.response.get("violations", [])
                    with open(self.axe_file, "a", newline="", encoding="utf-8") as f:
                        writer = csv.writer(f)
                        for violation in violations:
                            writer.writerow(
                                [
                                    university,
                                    flow,
                                    step,
                                    violation.get("id"),
                                    violation.get("impact"),
                                    violation.get("description"),
                                ]
                            )
                    return
                except Exception as retry_error:
                    error = retry_error
            print(f"      -> Warning: Axe audit failed at {step}: {error}")

    def run_all(self):
        urls_data = self._load_urls()
        
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=self.headless)
            
            for university, data in urls_data.items():
                if university not in self.selectors_map:
                    print(f"Skipping {university}: Selectors not mapped.")
                    continue
                    
                univ_selectors = self.selectors_map[university]
                
                # Context isolation for Candidate Flow
                candidate_context = browser.new_context(viewport={"width": 1920, "height": 1080})
                candidate_page = candidate_context.new_page()
                self.execute_candidate_flow(
                    candidate_page, 
                    university, 
                    data['homepage'], 
                    univ_selectors
                )
                candidate_context.close()
                
                # Context isolation for Researcher Flow
                researcher_context = browser.new_context(viewport={"width": 1920, "height": 1080})
                researcher_page = researcher_context.new_page()
                library_url = data.get('library_url', data['homepage'])
                self.execute_researcher_flow(
                    researcher_page, 
                    university, 
                    library_url, 
                    univ_selectors
                )
                researcher_context.close()
                
            browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Audit university portals.")
    parser.add_argument("--urls", default="urls.json", help="JSON file with portal URLs")
    parser.add_argument("--results", default="./audit_results", help="Output directory")
    parser.add_argument(
        "--headed", action="store_true", help="Show the Chromium window"
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=float(os.getenv("AUDIT_DELAY", "0")),
        help="Delay in seconds before each interaction",
    )
    args = parser.parse_args()
    auditor = AccessibilityAuditor(
        urls_file=args.urls,
        results_dir=args.results,
        headless=not args.headed,
        delay_min=args.delay,
        delay_max=args.delay,
    )
    auditor.run_all()
