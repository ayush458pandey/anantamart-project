/**
 * Serves /product/:slug with product-specific <head> tags.
 *
 * vercel.json rewrites /product/* here instead of straight to index.html. The
 * function fetches the product from the API, injects the tags into the built
 * shell, and returns it. The SPA then hydrates normally, so nothing about the
 * client-side behaviour changes — but a crawler now sees a real title,
 * description, canonical URL, Open Graph image and Product JSON-LD.
 *
 * If the API is slow or down, the generic shell is served rather than an error:
 * a working page with weaker metadata beats a broken one.
 */
import { readFile } from 'node:fs/promises';
import { join } from 'node:path';

import { buildProductHead, buildFallbackHead } from './_seo.js';

const DEFAULT_API_BASE_URL = 'https://api.ananta-mart.in/api';

// The Cloudflare Worker proxy intermittently closes connections mid-request
// (see src/api/axios.js). It is a pass-through, so talk to the API directly.
const isWorkerProxy = (url) => /\.workers\.dev(\/|$)/i.test(url || '');

const configured = process.env.VITE_API_URL;
const API_BASE_URL =
  configured && !isWorkerProxy(configured) ? configured : DEFAULT_API_BASE_URL;

// Keep the page responsive; the shell is served regardless after this.
const API_TIMEOUT_MS = 4000;

// The built index.html is read once per cold start.
let shellPromise = null;

function loadShell() {
  if (!shellPromise) {
    shellPromise = readFile(join(process.cwd(), 'dist', 'index.html'), 'utf8');
  }
  return shellPromise;
}

async function fetchProduct(slug) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), API_TIMEOUT_MS);

  try {
    const response = await fetch(
      `${API_BASE_URL}/products/by-slug/${encodeURIComponent(slug)}/`,
      { signal: controller.signal, headers: { Accept: 'application/json' } }
    );
    if (!response.ok) return null;
    return await response.json();
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

/**
 * Replace the placeholder block in index.html with the generated tags.
 * The shell carries `<!--SEO-->` where the tags belong.
 */
export function injectHead(shell, headHtml) {
  if (shell.includes('<!--SEO-->')) {
    return shell.replace('<!--SEO-->', headHtml);
  }
  // Defensive: if the marker is missing, still replace the title so the page
  // is not left with the generic one.
  return shell.replace(/<title>.*?<\/title>/, headHtml);
}

export default async function handler(request, response) {
  const url = new URL(request.url, `https://${request.headers.host}`);
  const slug = url.searchParams.get('slug') || '';

  let head;
  if (slug) {
    const product = await fetchProduct(slug);
    head = product ? buildProductHead(product, slug) : buildFallbackHead();
  } else {
    head = buildFallbackHead();
  }

  let shell;
  try {
    shell = await loadShell();
  } catch (error) {
    // The shell could not be read. Serving the generic page is still correct
    // for a visitor, but it must not be cached as if it were the real thing.
    response.setHeader('Cache-Control', 'no-store');
    response.setHeader('X-SEO-Fallback', `shell-unreadable: ${error.message}`);
    response.status(200).send(
      '<!doctype html><html><head><title>Ananta Mart</title></head>' +
        '<body><p>Loading…</p></body></html>'
    );
    return;
  }

  const html = injectHead(shell, head.html);

  response.setHeader('Content-Type', 'text/html; charset=utf-8');
  // Let the CDN cache it, but revalidate often enough that a price change
  // shows up quickly. `stale-while-revalidate` keeps it fast.
  response.setHeader(
    'Cache-Control',
    'public, max-age=0, s-maxage=600, stale-while-revalidate=86400'
  );
  response.status(200).send(html);
}
