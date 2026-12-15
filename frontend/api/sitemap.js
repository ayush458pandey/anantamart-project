/**
 * Proxies /sitemap.xml to the API, which generates it from the catalogue.
 *
 * The sitemap used to be a static file in public/, so it drifted: it listed 7
 * marketing pages while the catalogue held hundreds of products. Serving it
 * from Django keeps it in step with what is actually published.
 */
const API_BASE_URL =
  process.env.VITE_API_URL || 'https://api.ananta-mart.in/api';

// The sitemap lives at the API root, not under /api/.
const SITEMAP_URL = `${API_BASE_URL.replace(/\/api\/?$/, '')}/sitemap.xml`;

const TIMEOUT_MS = 8000;

export default async function handler(request, response) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);

  try {
    const upstream = await fetch(SITEMAP_URL, {
      signal: controller.signal,
      headers: { Accept: 'application/xml' },
    });

    if (!upstream.ok) {
      response.status(502).send('Sitemap unavailable');
      return;
    }

    const xml = await upstream.text();
    response.setHeader('Content-Type', 'application/xml; charset=utf-8');
    response.setHeader(
      'Cache-Control',
      'public, max-age=0, s-maxage=3600, stale-while-revalidate=86400'
    );
    response.status(200).send(xml);
  } catch {
    response.status(502).send('Sitemap unavailable');
  } finally {
    clearTimeout(timer);
  }
}
