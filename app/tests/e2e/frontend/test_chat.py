from google.genai.errors import ClientError
from playwright.sync_api import Page, expect

from backend.database import build_catalog
from tests.fixtures.documents import GUIDE, SOURCE_PAGE
from tests.fixtures.questions import POWER, RESOLUTION, WARRANTY
from tests.fixtures.responses import reply, tool


def submit(page: Page, question: str) -> None:
    field = page.get_by_role("textbox", name="Product question")
    field.fill(question)
    field.press("Enter")


class TestChat:
    def test_card_and_citation_link_to_the_same_energy_star_record(self, settings, page, gemini):
        path = "manuals/EX100.md"
        url = "https://www.energystar.gov/productfinder/product/certified-displays/details/123"
        guide = GUIDE.replace("https://manuals.viewsonic.com/example", url)
        (settings.documents / path).write_text(guide, encoding="utf-8")
        build_catalog(settings.documents, settings.catalog_db)
        gemini.side_effect = [
            tool("read_file", path=path),
            reply(
                "answer",
                "The EX100 delivers up to 65 W.",
                [{"path": path, "start_line": 15, "end_line": 15}],
                recommended_paths=[path],
            ),
        ]
        submit(page, POWER)
        for section in ("Recommended products", "Sources"):
            region = page.get_by_role("region", name=section)
            expect(region.get_by_role("link", name="Full record")).to_have_attribute(
                "href", "https://data.energystar.gov/resource/qbg3-d468.json?pd_id=123"
            )
        expect(page.get_by_role("link", name="Open source document")).to_have_attribute(
            "href", url + "#:~:text=USB%2DC%20power%20delivery,65%20W"
        )

    def test_recommendation_markdown_and_card_survive_mobile_reload(self, page, gemini):
        path = "manuals/EX100.md"
        question = "Which monitor can charge my laptop?"
        gemini.side_effect = [
            tool("read_file", path=path),
            reply(
                "answer",
                "### Charging options\n\n- Consider the **EX100**.\n\n"
                "| Product | Resolution | Power |\n| --- | --- | --- |\n"
                "| EX100 | 2560 x 1440 | 65 W |\n\n"
                "[Untrusted](https://example.com) ![pixel](https://example.com/track) "
                "<img src=x onerror=alert(1)>",
                [{"path": path, "start_line": 14, "end_line": 15}],
                recommended_paths=[path],
            ),
        ]
        submit(page, question)
        expect(page.get_by_role("heading", name="Charging options")).to_be_visible()
        expect(page.locator("li strong")).to_have_text("EX100")
        expect(page.get_by_role("cell", name="65 W")).to_be_visible()
        expect(page.locator(".answer a, .answer img")).to_have_count(0)
        card = page.get_by_role("region", name="Recommended products")
        expect(card.get_by_role("heading")).to_contain_text("EX100")
        expect(card.locator("dd")).to_have_text(["2560 x 1440", "65 W"])
        expect(card.get_by_role("link")).to_have_attribute(
            "href",
            "https://manuals.viewsonic.com/example#:~:text=Native%20Resolution%20(pixels),"
            "2560%20x%201440&text=USB%2DC%20power%20delivery,65%20W",
        )
        page.set_viewport_size({"width": 375, "height": 800})
        page.reload()
        page.get_by_role("button", name="Open sidebar").click()
        page.get_by_role("button", name=question).click()
        expect(card.get_by_role("link")).to_be_visible()
        expect(page.get_by_role("table")).to_be_visible()
        assert page.get_by_role("log").evaluate("log => log.scrollWidth <= log.clientWidth")
        scroll = page.locator(".answer div:has(> table)")
        scroll.evaluate("el => el.scrollLeft = 25")
        page.get_by_role("textbox", name="Product question").fill("Compare")
        assert scroll.evaluate("el => el.scrollLeft") > 0
        assert gemini.await_count == 2

    def test_citation_jump_follow_up_and_restored_history(self, page, gemini):
        path = "manuals/EX100.md"
        gemini.side_effect = [
            tool("read_file", path=path),
            reply(
                "answer",
                "The resolution is 2560 x 1440.",
                [{"path": path, "start_line": 14, "end_line": 14}],
            ),
            tool("read_file", path=path),
            reply(
                "answer",
                "The maximum USB-C power delivery is 65 W.",
                [{"path": path, "start_line": 15, "end_line": 15}],
            ),
            tool("search_content", query="warranty"),
            reply("not_found"),
        ]
        page.context.route(
            "https://manuals.viewsonic.com/**",
            lambda route: route.fulfill(content_type="text/html", body=SOURCE_PAGE),
        )
        submit(page, RESOLUTION)
        quote = page.locator("blockquote")
        expect(quote).to_have_text("| Native Resolution (pixels) | 2560 x 1440 |")
        link = page.get_by_role("link", name="Open source document")
        expect(link).to_have_attribute(
            "href",
            "https://manuals.viewsonic.com/example#:~:text=Native%20Resolution%20(pixels),2560%20x%201440",
        )
        with page.expect_popup() as popup:
            link.click()
        source = popup.value
        expect(source.get_by_text("2560 x 1440")).to_be_in_viewport()
        source.close()

        submit(page, POWER)
        expect(quote.last).to_have_text("| USB-C power delivery | 65 W |")
        page.get_by_role("button", name="New chat").click()
        expect(quote).to_have_count(0)
        submit(page, WARRANTY)
        missing = page.get_by_text("couldn't find", exact=False)
        expect(missing).to_be_visible()
        expect(page.locator("article").last.locator("blockquote")).to_have_count(0)
        page.reload()
        page.get_by_role("button", name=RESOLUTION).click()
        expect(quote).to_have_count(2)
        expect(quote.last).to_contain_text("65 W")
        expect(missing).to_have_count(0)
        page.get_by_role("button", name=WARRANTY).click()
        expect(missing).to_be_visible()
        expect(quote).to_have_count(0)
        assert gemini.await_count == 6

    def test_rate_limit_preserves_draft_and_allows_manual_retry(self, page, gemini):
        gemini.side_effect = [
            ClientError(429, {"error": {"message": "quota exceeded"}}),
            tool("search_content", query="warranty"),
            reply("not_found"),
        ]
        submit(page, WARRANTY)
        expect(page.get_by_role("alert")).to_contain_text("request limit")
        field = page.get_by_role("textbox", name="Product question")
        expect(field).to_have_value(WARRANTY)
        expect(page.locator("article")).to_have_count(0)
        assert gemini.await_count == 1
        field.press("Enter")
        expect(page.get_by_text("couldn't find", exact=False)).to_be_visible()
        expect(page.get_by_role("alert")).to_have_count(0)

    def test_mobile_temporary_key_clears_on_refresh(self, page, settings, gemini):
        settings.api_key = ""
        page.set_viewport_size({"width": 390, "height": 844})
        page.get_by_role("button", name="Open sidebar").click()
        page.get_by_role("button", name="Settings", exact=True).click()
        key = page.get_by_label("Gemini API key", exact=True)
        expect(key).to_have_attribute("type", "password")
        key.fill("temporary-demo-key")
        page.get_by_role("button", name="Save").click()
        follow_up = "Which monitor and laptop are you connecting?"
        gemini.side_effect = [reply("clarify_model", follow_up)]
        submit(page, "Which input should I use?")
        expect(page.get_by_text(follow_up)).to_be_visible()
        page.reload()
        submit(page, RESOLUTION)
        expect(page.get_by_role("alert")).to_contain_text("Add a key in Settings")
        assert gemini.await_count == 1
