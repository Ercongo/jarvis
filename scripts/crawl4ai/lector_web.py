"""Lector de webs con navegador real (Crawl4AI + Chromium sin ventana) para las páginas que bloquean la lectura simple
de Athena (403, contenido cargado con JavaScript). Uso: lector_web.py URL [limite]. Escribe Markdown en stdout."""
import asyncio
import sys

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode


async def leer(url: str) -> str:
    nav = BrowserConfig(headless=True, verbose=False, text_mode=True)
    cfg = CrawlerRunConfig(cache_mode=CacheMode.BYPASS, page_timeout=40000, excluded_tags=["nav", "footer", "header",
                           "aside", "form"], remove_overlay_elements=True, word_count_threshold=8)
    async with AsyncWebCrawler(config=nav) as c:
        r = await c.arun(url=url, config=cfg)
        if not r.success:
            return ""
        md = r.markdown
        return (getattr(md, "fit_markdown", None) or getattr(md, "raw_markdown", None) or str(md) or "")


if __name__ == "__main__":
    limite = int(sys.argv[2]) if len(sys.argv) > 2 else 12000
    try:
        print(asyncio.run(leer(sys.argv[1]))[:limite])
    except Exception as e:                       # sin salida = Athena se queda con lo que tenía
        print(f"", end="")
        sys.stderr.write(f"lector_web: {e!r}\n")
