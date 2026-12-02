import { expect, test, type Page } from "@playwright/test";

const SEARCH_TERM = "Amistar";
const VIEWPORT_HEIGHT = 800;
const WIDTHS = [360, 768, 1280] as const;
const MOBILE_WIDTH = 360;
const MIN_TARGET_SIZE = 48;
const MIN_TARGET_GAP = 8;

const TOUCH_TARGET_SELECTOR = [
    "button",
    "a[href]",
    "input:not([type=hidden])",
    "select",
    "textarea",
    "summary",
    "[role=button]",
    "[role=switch]",
    "[role=radio]",
    "[role=tab]",
    "[role=option]",
].join(", ");

interface View {
    name: string;
    path: string;
}

interface TouchTarget {
    name: string;
    x: number;
    y: number;
    width: number;
    height: number;
}

let productId = "";

const getViews = (): View[] => [
    { name: "Strona główna", path: "/" },
    { name: "Lista wyników", path: `/results?q=${SEARCH_TERM}` },
    {
        name: "Lista wyników z filtrami",
        path: "/results?crops=ziemniak&pests=stonka%20ziemniaczana",
    },
    { name: "Karta środka", path: `/products/${productId}` },
    { name: "Zamienniki", path: `/products/${productId}/alternatives` },
    { name: "Podgląd etykiety", path: `/products/${productId}/label` },
];

const openView = async (page: Page, path: string) => {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
};

const hasHorizontalScroll = (page: Page) => {
    return page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth,
    );
};

const collectTouchTargets = (page: Page) => {
    return page.evaluate((selector) => {
        const describe = (element: Element) => {
            const label =
                element.getAttribute("aria-label") ??
                element.getAttribute("placeholder") ??
                element.textContent ??
                "";
            const text = label.replace(/\s+/g, " ").trim().slice(0, 40);
            return `<${element.tagName.toLowerCase()}> "${text}"`;
        };

        const isVisible = (element: Element) => {
            const rect = element.getBoundingClientRect();
            return (
                element.checkVisibility({
                    contentVisibilityAuto: true,
                    visibilityProperty: true,
                }) &&
                rect.width > 0 &&
                rect.height > 0
            );
        };

        const getTouchArea = (element: Element) => {
            const parent = element.parentElement;
            if (
                element.tagName === "INPUT" &&
                parent &&
                parseFloat(getComputedStyle(parent).borderTopWidth) > 0
            ) {
                return parent;
            }
            return element;
        };

        return Array.from(document.querySelectorAll(selector))
            .filter(isVisible)
            .filter((element) => !element.parentElement?.closest(selector))
            .map((element) => {
                const rect = getTouchArea(element).getBoundingClientRect();
                return {
                    name: describe(element),
                    x: rect.x + window.scrollX,
                    y: rect.y + window.scrollY,
                    width: rect.width,
                    height: rect.height,
                };
            });
    }, TOUCH_TARGET_SELECTOR);
};

const formatSize = (target: TouchTarget) => {
    return `${Math.round(target.width)}×${Math.round(target.height)} px`;
};

const findTooSmallTargets = (targets: TouchTarget[]) => {
    return targets
        .filter(
            (target) =>
                target.width < MIN_TARGET_SIZE ||
                target.height < MIN_TARGET_SIZE,
        )
        .map((target) => `${target.name}: ${formatSize(target)}`);
};

const getGap = (first: TouchTarget, second: TouchTarget) => {
    const horizontalGap = Math.max(
        second.x - (first.x + first.width),
        first.x - (second.x + second.width),
    );
    const verticalGap = Math.max(
        second.y - (first.y + first.height),
        first.y - (second.y + second.height),
    );
    return Math.max(horizontalGap, verticalGap);
};

const findTooCloseTargets = (targets: TouchTarget[]) => {
    const violations: string[] = [];

    targets.forEach((first, index) => {
        targets.slice(index + 1).forEach((second) => {
            const gap = getGap(first, second);
            if (gap < MIN_TARGET_GAP) {
                violations.push(
                    `${first.name} ↔ ${second.name}: ${Math.round(gap)} px`,
                );
            }
        });
    });

    return violations;
};

test.beforeAll(async ({ browser }) => {
    const page = await browser.newPage();
    await openView(page, `/results?q=${SEARCH_TERM}`);
    const href = await page
        .locator("main a[href^='/products/']")
        .first()
        .getAttribute("href");
    await page.close();

    productId = href?.split("/")[2] ?? "";
    expect(productId, "Brak wyników dla frazy testowej").not.toBe("");
});

test.describe("TC-04 / WNF-03: brak przewijania w poziomie", () => {
    for (const width of WIDTHS) {
        test(`szerokość ${width} px`, async ({ page }) => {
            await page.setViewportSize({ width, height: VIEWPORT_HEIGHT });

            for (const view of getViews()) {
                await test.step(view.name, async () => {
                    await openView(page, view.path);
                    expect(
                        await hasHorizontalScroll(page),
                        `${view.name} (${view.path}) wymaga przewijania w poziomie`,
                    ).toBe(false);
                });
            }
        });
    }
});

test.describe("TC-04 / WNF-04: elementy dotykowe", () => {
    test.beforeEach(async ({ page }) => {
        await page.setViewportSize({
            width: MOBILE_WIDTH,
            height: VIEWPORT_HEIGHT,
        });
    });

    test("wymiary co najmniej 48×48 px", async ({ page }) => {
        for (const view of getViews()) {
            await test.step(view.name, async () => {
                await openView(page, view.path);
                const targets = await collectTouchTargets(page);
                expect.soft(findTooSmallTargets(targets), view.name).toEqual(
                    [],
                );
            });
        }
    });

    test("odstęp między elementami co najmniej 8 px", async ({ page }) => {
        for (const view of getViews()) {
            await test.step(view.name, async () => {
                await openView(page, view.path);
                const targets = await collectTouchTargets(page);
                expect.soft(findTooCloseTargets(targets), view.name).toEqual(
                    [],
                );
            });
        }
    });
});
