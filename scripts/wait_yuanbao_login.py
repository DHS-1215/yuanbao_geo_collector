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



# YUANBAO_KNOWN_PROMO_V1
# Deliberately narrow. Never close login, captcha, security or unknown dialogs.
_PROMO_CONTAINER = 'div[class*="unified-guide-content_content__"]'
_PROMO_CTA = 'button[data-testid="unified-guide-cta"]'
_PROMO_CLOSE = (
    'button[aria-label="\u5173\u95ed"]'
    '[class*="unified-guide-content_closeBtn__"]'
)
_STABLE_READY_SECONDS = 5.0


def dismiss_known_promo(page) -> bool:
    """Close a recognized Yuanbao unified-guide promotion, if present.

    Return False if a recognized promotion remains blocking the page.
    Unknown overlays are left untouched; click(trial=True) readiness rejects
    blocked controls without submitting a real click.
    """
    containers = page.locator(_PROMO_CONTAINER)
    if containers.count() > 5:
        print("[PROMO] Too many matching containers; waiting for manual review")
        return False

    for index in range(containers.count()):
        dialog = containers.nth(index)
        if not dialog.is_visible():
            continue
        if dialog.locator(_PROMO_CTA).count() != 1:
            continue

        close = dialog.locator(_PROMO_CLOSE)
        if close.count() != 1 or not close.first.is_visible():
            print("[PROMO] Known promotion has no unique close button; waiting")
            return False

        try:
            close.first.click(timeout=3000)
            dialog.wait_for(state="hidden", timeout=4000)
        except Exception as exc:
            print("[PROMO] Close not confirmed:", type(exc).__name__, str(exc)[:150])
            return False
        print("[PROMO] Unified-guide promotion closed")

    # Recheck after clicking. Do not allow a still-visible known dialog through.
    containers = page.locator(_PROMO_CONTAINER)
    return not any(
        containers.nth(index).is_visible()
        and containers.nth(index).locator(_PROMO_CTA).count() == 1
        for index in range(containers.count())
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
        ready_since = None

        while time.monotonic() < deadline:
            # Clear only the recognized promotion before testing readiness.
            # Manual login gate remains in the BAT; no credentials are touched.
            promo_clear = dismiss_known_promo(page)
            ready = promo_clear and yuanbao_ready(page)
            now = time.monotonic()

            if ready:
                if ready_since is None:
                    ready_since = now
                    print("[LOGIN] Ready candidate; checking 5s stability...")
                if now - ready_since >= _STABLE_READY_SECONDS:
                    print("[PASS] Yuanbao login and page readiness stable.")
                    return
            else:
                if ready_since is not None:
                    print("[LOGIN] Page changed; resetting readiness stability")
                ready_since = None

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
