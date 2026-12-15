/**
 * Builds the <head> for a product page.
 *
 * The SPA renders product pages client-side, so a crawler that does not run
 * JavaScript (Bing, LinkedIn, WhatsApp, Slack, Facebook) only ever saw the
 * generic shell — and, worse, a canonical pointing at the homepage, which told
 * Google every product was a duplicate. This module produces the tags that the
 * edge function injects into the served HTML.
 *
 * Kept free of Node and Vercel APIs so it can be unit-tested directly.
 */

export const SITE_URL = 'https://ananta-mart.in';
export const SITE_NAME = 'Ananta Mart';
export const DEFAULT_OG_IMAGE = `${SITE_URL}/og-default.png`;

/** Collapse whitespace and cap length, so a long description stays a snippet. */
export function truncate(text, max = 160) {
  const clean = String(text || '')
    .replace(/\s+/g, ' ')
    .trim();
  if (clean.length <= max) return clean;
  // Cut on a word boundary rather than mid-word.
  const clipped = clean.slice(0, max - 1);
  const lastSpace = clipped.lastIndexOf(' ');
  return `${(lastSpace > max * 0.6 ? clipped.slice(0, lastSpace) : clipped).trimEnd()}…`;
}

/** Escape a value for use inside an HTML attribute or text node. */
export function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

/**
 * Serialise JSON-LD for embedding in a <script> tag.
 * `<` is escaped so a product name containing "</script>" cannot break out.
 */
export function serializeJsonLd(data) {
  return JSON.stringify(data).replace(/</g, '\\u003c');
}

function firstImage(product) {
  const images = Array.isArray(product?.images) ? product.images : [];
  const primary = images.find((img) => img?.is_primary) || images[0];
  return primary?.image_url || product?.image_url || null;
}

function availability(product) {
  const status = product?.stock_status;
  if (status === 'out-of-stock') return 'https://schema.org/OutOfStock';
  if (status === 'low-stock') return 'https://schema.org/LimitedAvailability';
  return 'https://schema.org/InStock';
}

/** A description that reads well even when the catalogue text is thin. */
export function buildDescription(product) {
  const raw = (product?.description || '').trim();
  // Some rows carry a single character of placeholder text.
  if (raw.length > 20) return truncate(raw, 160);

  const parts = [product?.name];
  if (product?.brand_name) parts.push(`by ${product.brand_name}`);
  if (product?.category_name) parts.push(`in ${product.category_name}`);
  return truncate(
    `${parts.filter(Boolean).join(' ')}. Buy wholesale online at ${SITE_NAME}.`,
    160
  );
}

export function buildTitle(product) {
  const name = (product?.name || '').trim();
  if (!name) return `${SITE_NAME} - B2B Wholesale Platform`;
  return truncate(`${name} | ${SITE_NAME}`, 60);
}

/** Schema.org Product, which is what produces price/stock rich results. */
export function buildProductJsonLd(product, canonicalUrl) {
  const image = firstImage(product);
  const price = product?.base_price ?? product?.mrp;

  const data = {
    '@context': 'https://schema.org',
    '@type': 'Product',
    name: product?.name,
    description: buildDescription(product),
    sku: product?.sku || undefined,
    url: canonicalUrl,
    image: image ? [image] : undefined,
    brand: product?.brand_name
      ? { '@type': 'Brand', name: product.brand_name }
      : undefined,
    category: product?.category_name || undefined,
  };

  if (price != null) {
    data.offers = {
      '@type': 'Offer',
      url: canonicalUrl,
      priceCurrency: 'INR',
      price: String(price),
      availability: availability(product),
      itemCondition: 'https://schema.org/NewCondition',
      seller: { '@type': 'Organization', name: SITE_NAME },
    };
  }

  // Drop undefined keys so the JSON stays clean.
  return JSON.parse(JSON.stringify(data));
}

export function buildBreadcrumbJsonLd(product, canonicalUrl) {
  const crumbs = [{ name: 'Home', item: `${SITE_URL}/` }];
  if (product?.category_name) {
    crumbs.push({ name: product.category_name, item: `${SITE_URL}/` });
  }
  crumbs.push({ name: product.name, item: canonicalUrl });

  return {
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: crumbs.map((crumb, index) => ({
      '@type': 'ListItem',
      position: index + 1,
      name: crumb.name,
      item: crumb.item,
    })),
  };
}

/**
 * The full tag block for a product page.
 * @param {object} product  the API payload
 * @param {string} slug     the requested slug, used for the canonical URL
 */
export function buildProductHead(product, slug) {
  const canonicalUrl = `${SITE_URL}/product/${slug}`;
  const title = buildTitle(product);
  const description = buildDescription(product);
  const image = firstImage(product) || DEFAULT_OG_IMAGE;

  const jsonLd = [
    buildProductJsonLd(product, canonicalUrl),
    buildBreadcrumbJsonLd(product, canonicalUrl),
  ];

  return {
    title,
    description,
    canonicalUrl,
    image,
    jsonLd,
    html: renderHeadHtml({ title, description, canonicalUrl, image, jsonLd }),
  };
}

/** The generic tags used when a product cannot be resolved. */
export function buildFallbackHead() {
  const title = `${SITE_NAME} - B2B Wholesale Platform`;
  const description =
    'Ananta Mart is a one-stop B2B wholesale platform where you can buy all kinds of products at competitive prices.';
  const canonicalUrl = `${SITE_URL}/`;

  return {
    title,
    description,
    canonicalUrl,
    image: DEFAULT_OG_IMAGE,
    jsonLd: [],
    html: renderHeadHtml({
      title,
      description,
      canonicalUrl,
      image: DEFAULT_OG_IMAGE,
      jsonLd: [],
    }),
  };
}

export function renderHeadHtml({ title, description, canonicalUrl, image, jsonLd }) {
  const t = escapeHtml(title);
  const d = escapeHtml(description);
  const u = escapeHtml(canonicalUrl);
  const i = escapeHtml(image);

  const tags = [
    `<title>${t}</title>`,
    `<meta name="description" content="${d}" />`,
    `<link rel="canonical" href="${u}" />`,
    `<meta property="og:type" content="product" />`,
    `<meta property="og:site_name" content="${escapeHtml(SITE_NAME)}" />`,
    `<meta property="og:title" content="${t}" />`,
    `<meta property="og:description" content="${d}" />`,
    `<meta property="og:url" content="${u}" />`,
    `<meta property="og:image" content="${i}" />`,
    `<meta name="twitter:card" content="summary_large_image" />`,
    `<meta name="twitter:title" content="${t}" />`,
    `<meta name="twitter:description" content="${d}" />`,
    `<meta name="twitter:image" content="${i}" />`,
  ];

  for (const block of jsonLd) {
    tags.push(
      `<script type="application/ld+json">${serializeJsonLd(block)}</script>`
    );
  }

  return tags.join('\n  ');
}
