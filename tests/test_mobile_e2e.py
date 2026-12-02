import asyncio
import os
import subprocess
import time
import pytest
from pathlib import Path
from playwright.async_api import async_playwright

SERVER_PORT = 8000
BASE_URL = f"http://127.0.0.1:{SERVER_PORT}"
SCREENSHOT_DIR = Path(__file__).parent / "screenshots"


@pytest.fixture(scope="module")
def live_server():
    """Start uvicorn server in a background process."""
    env = os.environ.copy()
    python_exe = Path(__file__).resolve().parent.parent / ".venv" / "Scripts" / "python.exe"

    proc = subprocess.Popen(
        [
            str(python_exe),
            "-m",
            "uvicorn",
            "backend.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(SERVER_PORT),
        ],
        cwd=str(Path(__file__).resolve().parent.parent),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    import urllib.request
    ready = False
    for _ in range(30):
        time.sleep(0.5)
        try:
            with urllib.request.urlopen(f"{BASE_URL}/api/health", timeout=1) as resp:
                if resp.status == 200:
                    ready = True
                    break
        except Exception:
            pass

    if not ready:
        proc.terminate()
        raise RuntimeError("Live server failed to start within 15 seconds")

    yield proc

    proc.terminate()
    proc.wait()


@pytest.mark.asyncio
async def test_mobile_e2e_flow_iphone_and_pixel(live_server):
    """Run full ordering workflow in mobile emulation on iPhone 14 and Pixel 7."""
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

    devices = [
        {
            "name": "iPhone 14",
            "viewport": {"width": 390, "height": 844},
            "user_agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1",
            "prefix": "iphone14",
        },
        {
            "name": "Pixel 7",
            "viewport": {"width": 412, "height": 915},
            "user_agent": "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/116.0.0.0 Mobile Safari/537.36",
            "prefix": "pixel7",
        },
    ]

    async with async_playwright() as p:
        for dev in devices:
            print(f"\n--- Testing on {dev['name']} ---")
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                viewport=dev["viewport"],
                user_agent=dev["user_agent"],
                is_mobile=True,
                has_touch=True,
            )
            page = await context.new_page()
            page.on("console", lambda m: print(f"[{dev['name']} CONSOLE]", m.text))
            page.on("pageerror", lambda err: print(f"[{dev['name']} PAGEERROR]", err))

            # 1. Open App
            await page.goto(BASE_URL)
            await page.wait_for_selector("header")
            await page.wait_for_timeout(2000)

            # Screenshot: Welcome screen
            welcome_path = SCREENSHOT_DIR / f"{dev['prefix']}_01_welcome.png"
            await page.screenshot(path=str(welcome_path))
            print(f"Captured: {welcome_path.name}")

            # 2. Start Order Flow
            input_box = page.locator("input[placeholder*='Nhập tin nhắn']")
            await input_box.fill("Tôi muốn tạo đơn giao hàng")
            await page.keyboard.press("Enter")
            await page.wait_for_timeout(2500)

            # 3. Enter Pickup Address
            await input_box.fill("123 Cầu Giấy, Hà Nội")
            await page.keyboard.press("Enter")
            await page.wait_for_timeout(2500)

            # 4. Enter Delivery Address
            await input_box.fill("456 Hoàn Kiếm, Hà Nội")
            await page.keyboard.press("Enter")
            await page.wait_for_timeout(2500)

            # 5. Enter Recipient Name & Phone
            await input_box.fill("Nguyễn Văn Nam - 0987654321")
            await page.keyboard.press("Enter")
            await page.wait_for_timeout(2500)

            # 6. Select Item Type
            item_btn = page.locator("button:has-text('Quần áo')").first
            if await item_btn.is_visible():
                await item_btn.click()
            else:
                await input_box.fill("Quần áo thời trang")
                await page.keyboard.press("Enter")
            await page.wait_for_timeout(2500)

            # 7. Select Weight
            weight_btn = page.locator("button:has-text('1-3kg')").first
            if await weight_btn.is_visible():
                await weight_btn.click()
            else:
                await input_box.fill("2kg")
                await page.keyboard.press("Enter")
            await page.wait_for_timeout(2500)

            # 8. Select Service
            service_btn = page.locator("button:has-text('Giao nhanh')").first
            if await service_btn.is_visible():
                await service_btn.click()
            else:
                await input_box.fill("Giao nhanh")
                await page.keyboard.press("Enter")
            await page.wait_for_timeout(2500)

            # 9. Select COD
            cod_btn = page.locator("button:has-text('Không thu hộ')").first
            if await cod_btn.is_visible():
                await cod_btn.click()
            else:
                await input_box.fill("Không thu hộ")
                await page.keyboard.press("Enter")

            # Wait for Quote Card to appear
            await page.wait_for_selector("text=Báo Giá Vận Chuyển", timeout=10000)
            await page.wait_for_timeout(1000)

            # Screenshot: Quote Card displayed
            quote_path = SCREENSHOT_DIR / f"{dev['prefix']}_02_quote_card.png"
            await page.screenshot(path=str(quote_path))
            print(f"Captured: {quote_path.name}")

            # 10. Click "Tiếp tục" on Quote Card
            continue_btn = page.locator("button:has-text('Tiếp tục')").last
            if await continue_btn.is_visible():
                await continue_btn.click()
            else:
                confirm_btn = page.locator("button:has-text('Xác nhận thông tin')").first
                await confirm_btn.click()

            # Wait for Summary Card
            await page.wait_for_selector("text=Xác Nhận Đơn Hàng", timeout=10000)
            await page.wait_for_timeout(1000)

            # Screenshot: Order Summary Card
            summary_path = SCREENSHOT_DIR / f"{dev['prefix']}_03_order_summary.png"
            await page.screenshot(path=str(summary_path))
            print(f"Captured: {summary_path.name}")

            # 11. Click "Xác nhận đặt đơn"
            order_confirm = page.locator("button:has-text('Xác nhận đặt đơn')").last
            await order_confirm.click()

            # Wait for Payment Selection Card
            await page.wait_for_selector("text=Phương Thức Thanh Toán", timeout=10000)
            await page.wait_for_timeout(1000)

            # 12. Choose VietQR Payment
            qr_opt = page.locator("button:has-text('Chuyển khoản VietQR')").first
            await qr_opt.click()

            # Wait for QR Card
            await page.wait_for_selector("text=VietQR Thanh Toán", timeout=10000)
            await page.wait_for_timeout(2500)

            # Screenshot: VietQR Payment Card
            vietqr_path = SCREENSHOT_DIR / f"{dev['prefix']}_04_vietqr_card.png"
            await page.screenshot(path=str(vietqr_path))
            print(f"Captured: {vietqr_path.name}")

            # 13. Click "Tôi đã chuyển khoản"
            await page.evaluate("""
                () => {
                    const btn = [...document.querySelectorAll('button')].find(b => b.textContent.includes('Tôi đã chuyển khoản'));
                    if (btn) btn.click();
                }
            """)

            # Wait for Success Card
            try:
                await page.wait_for_selector("text=Đặt Đơn Thành Công", timeout=25000)
            except Exception as e:
                dump_path = SCREENSHOT_DIR / f"{dev['prefix']}_failed_dump.html"
                dump_path.write_text(await page.content(), encoding="utf-8")
                await page.screenshot(path=str(SCREENSHOT_DIR / f"{dev['prefix']}_failed.png"))
                print(f"FAILED DUMP SAVED TO {dump_path}")
                raise e
            await page.wait_for_timeout(2000)

            # Screenshot: Order Completed & Success Card
            success_path = SCREENSHOT_DIR / f"{dev['prefix']}_05_order_success.png"
            await page.screenshot(path=str(success_path))
            print(f"Captured: {success_path.name}")

            # Verify order code generated
            content = await page.content()
            assert "GH-" in content, "Order code was not generated!"

            await browser.close()
