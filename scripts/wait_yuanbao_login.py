import argparse
import time

from playwright.sync_api import sync_playwright

from app.browser.cdp import (
    connect_cdp,
    find_page_by_url,
)
from app.core.config import get_settings
from app.yuanbao.selectors import (
    INPUT_SELECTOR,
    MODEL_SWITCH_SELECTOR,
    NEW_CHAT_SELECTOR,
)


def locator_actionable(
        page,
        selector: str,
) -> bool:
    try:
        locator = page.locator(
            selector
        ).first

        if (
            locator.count() == 0
            or not locator.is_visible()
        ):
            return False

        locator.click(
            trial=True,
            timeout=1000,
        )

        return True

    except Exception:
        return False


def yuanbao_ready(
        page,
) -> bool:
    return all(
        (
            locator_actionable(
                page,
                NEW_CHAT_SELECTOR,
            ),
            locator_actionable(
                page,
                INPUT_SELECTOR,
            ),
            locator_actionable(
                page,
                MODEL_SWITCH_SELECTOR,
            ),
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--timeout",
        type=int,
        default=1800,
        help="等待登录完成的最长秒数",
    )

    args = parser.parse_args()

    settings = get_settings()

    with sync_playwright() as playwright:
        browser = connect_cdp(
            playwright,
            settings.cdp_url,
        )

        page = find_page_by_url(
            browser,
            settings.yuanbao_url,
        )

        print()
        print(
            "[LOGIN] Waiting for "
            "Tencent Yuanbao login..."
        )
        print(
            "[LOGIN] Please finish "
            "QR-code login in Chrome."
        )
        print(
            "[LOGIN] Collection will "
            "start automatically after "
            "the page is ready."
        )
        print()

        deadline = (
            time.monotonic()
            + args.timeout
        )

        last_message = 0.0

        while time.monotonic() < deadline:
            if yuanbao_ready(page):
                print(
                    "[PASS] Yuanbao login "
                    "and page readiness confirmed."
                )
                return

            now = time.monotonic()

            if now - last_message >= 5:
                print(
                    "[WAIT] Login is not "
                    "ready yet..."
                )
                last_message = now

            page.wait_for_timeout(
                1000
            )

        print(
            "[ERROR] Waiting for "
            "Yuanbao login timed out."
        )

        raise SystemExit(1)


if __name__ == "__main__":
    main()
