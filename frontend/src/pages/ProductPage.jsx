import { useState, useEffect, lazy, Suspense } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import { Package, ArrowLeft, ChevronRight } from 'lucide-react';
import { productService } from '../api/services/productService';
import { useCart } from '../context/useCart';
import { useRecentlyViewed } from '../context/useRecentlyViewed';
import ProductCard from '../components/ProductCard';

const ProductDetail = lazy(() => import('../components/ProductDetail'));

const normalizeProductImage = (product) => ({
  ...product,
  image: product.image_url || product.images?.[0]?.image_url || product.images?.[0]?.image || product.image,
});

export default function ProductPage() {
  const { slug } = useParams();
  const navigate = useNavigate();
  const { addToCart, cart, removeFromCart, updateQuantity } = useCart();
  const { addRecentlyViewed } = useRecentlyViewed();

  const [product, setProduct] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [related, setRelated] = useState([]);

  useEffect(() => {
    let cancelled = false;

    const fetchProduct = async () => {
      setLoading(true);
      setError(null);
      try {
        const data = /^\d+$/.test(slug)
          ? await productService.getProductById(slug)
          : await productService.getProductBySlug(slug);
        if (!cancelled) {
          const normalized = normalizeProductImage(data);
          setProduct(normalized);
          addRecentlyViewed(normalized);
        }
      } catch (err) {
        if (!cancelled) {
          console.error('Failed to load product:', err);
          setError(err.response?.status === 404 ? 'Product not found.' : 'Could not load this product.');
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    };

    if (slug) fetchProduct();
    return () => { cancelled = true; };
  }, [slug]);

  // Related products: same subcategory first, then same category.
  useEffect(() => {
    let cancelled = false;
    if (!product) return;

    const fetchRelated = async () => {
      try {
        const params = product.subcategory
          ? { subcategory: product.subcategory }
          : product.category
            ? { category: product.category }
            : null;
        if (!params) return;
        const data = await productService.getAllProducts(params);
        const list = Array.isArray(data) ? data : (data?.results || []);
        if (!cancelled) {
          setRelated(
            list
              .filter((p) => String(p.id) !== String(product.id))
              .slice(0, 8)
              .map(normalizeProductImage)
          );
        }
      } catch (err) {
        console.error('Failed to load related products:', err);
      }
    };

    fetchRelated();
    return () => { cancelled = true; };
  }, [product]);

  // Update document title for SEO
  useEffect(() => {
    if (product?.name) {
      document.title = `${product.name} | Anantamart`;
    }
    return () => { document.title = 'Anantamart'; };
  }, [product]);

  const handleBack = () => {
    if (window.history.length > 1) {
      navigate(-1);
    } else {
      navigate('/');
    }
  };

  if (loading) {
    return (
      <div className="bg-gray-50 min-h-screen">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-4 animate-pulse" aria-busy="true" aria-label="Loading product">
          {/* Breadcrumb skeleton */}
          <div className="flex items-center gap-2 mb-4">
            <div className="h-4 w-16 bg-gray-200 rounded" />
            <div className="h-4 w-4 bg-gray-200 rounded" />
            <div className="h-4 w-28 bg-gray-200 rounded" />
            <div className="h-4 w-4 bg-gray-200 rounded" />
            <div className="h-4 w-40 bg-gray-200 rounded" />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 sm:gap-6 lg:gap-8">
            {/* Gallery skeleton */}
            <div className="lg:sticky lg:top-24 lg:self-start">
              <div className="flex flex-col-reverse sm:flex-row gap-3">
                <div className="hidden sm:flex sm:flex-col gap-2">
                  {[1, 2, 3, 4].map((i) => (
                    <div key={i} className="w-16 h-16 rounded-xl bg-gray-200 flex-shrink-0" />
                  ))}
                </div>
                <div className="flex-1 aspect-square rounded-2xl bg-gray-200" />
              </div>
            </div>

            {/* Info cards skeleton */}
            <div className="space-y-4">
              <div className="bg-white border border-gray-200 rounded-2xl p-5">
                <div className="h-4 w-24 bg-gray-200 rounded mb-2" />
                <div className="h-7 w-3/4 bg-gray-200 rounded mb-2" />
                <div className="h-4 w-2/5 bg-gray-200 rounded mb-5" />
                <div className="flex gap-3 mb-6">
                  <div className="h-10 w-28 rounded-lg bg-gray-200" />
                  <div className="h-6 w-20 bg-gray-200 rounded self-center" />
                </div>
                <div className="grid grid-cols-3 gap-3 pt-5 border-t border-gray-100">
                  {[1, 2, 3].map((i) => (
                    <div key={i} className="flex flex-col items-center gap-2">
                      <div className="w-10 h-10 rounded-full bg-gray-200" />
                      <div className="h-3 w-16 bg-gray-200 rounded" />
                    </div>
                  ))}
                </div>
              </div>

              <div className="bg-white border border-gray-200 rounded-2xl p-5 space-y-4">
                <div className="h-4 w-24 bg-gray-200 rounded" />
                <div className="h-12 w-40 bg-gray-200 rounded-xl" />
                <div className="h-12 w-full bg-gray-200 rounded-xl" />
              </div>

              <div className="bg-white border border-gray-200 rounded-2xl p-5 space-y-3">
                <div className="h-5 w-28 bg-gray-200 rounded mb-2" />
                {[1, 2, 3, 4].map((i) => (
                  <div key={i} className="flex justify-between py-2 border-b border-gray-100 last:border-0">
                    <div className="h-4 w-24 bg-gray-200 rounded" />
                    <div className="h-4 w-32 bg-gray-200 rounded" />
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (error || !product) {
    return (
      <div className="max-w-2xl mx-auto py-16 px-4 text-center">
        <Package className="w-16 h-16 text-gray-300 mx-auto mb-4" />
        <h1 className="text-xl font-bold text-gray-900 mb-2">{error || 'Product not found'}</h1>
        <p className="text-sm text-gray-500 mb-6">The product you are looking for may have been removed or is unavailable.</p>
        <button
          onClick={() => navigate('/')}
          className="inline-flex items-center gap-2 bg-emerald-600 hover:bg-emerald-700 text-white font-semibold px-5 py-2.5 rounded-lg transition-colors"
        >
          <ArrowLeft className="w-4 h-4" />
          Back to catalog
        </button>
      </div>
    );
  }

  return (
    <div className="bg-gray-50 min-h-screen">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 py-4">
        {/* Breadcrumb */}
        <nav className="flex items-center flex-wrap gap-1 text-xs sm:text-sm text-gray-500 mb-4">
          <Link to="/" className="hover:text-emerald-600 transition-colors">Home</Link>
          {product.category_name && (
            <>
              <ChevronRight className="w-3.5 h-3.5 text-gray-300" />
              <span>{product.category_name}</span>
            </>
          )}
          <ChevronRight className="w-3.5 h-3.5 text-gray-300" />
          <span className="text-gray-700 font-medium truncate max-w-[200px] sm:max-w-none">{product.name}</span>
        </nav>

        <Suspense fallback={
          <div className="min-h-[60vh] flex items-center justify-center">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-emerald-600"></div>
          </div>
        }>
          <ProductDetail
            product={product}
            embedded
            onClose={handleBack}
            onAddToCart={addToCart}
            onBrandClick={(brandName, brandId) => {
              navigate(`/?brand=${encodeURIComponent(brandId || brandName)}`);
            }}
          />
        </Suspense>

        {related.length > 0 && (
          <section className="mt-10 pb-8">
            <h2 className="text-base sm:text-lg font-bold text-gray-900 mb-4">Related Products</h2>
            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-2.5 sm:gap-3 md:gap-4">
              {related.map((item, index) => (
                <ProductCard
                  key={item.id}
                  product={item}
                  cart={cart}
                  removeFromCart={removeFromCart}
                  updateQuantity={updateQuantity}
                  onAddToCart={addToCart}
                  onViewDetails={() => navigate(`/product/${item.slug || item.id}`)}
                  priority={index < 4}
                />
              ))}
            </div>
          </section>
        )}
      </div>
    </div>
  );
}
