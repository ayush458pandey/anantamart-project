import React, { lazy, Suspense } from 'react';
import { Navigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';
import { getTaxFromInclusive } from '../utils/priceUtils';

// Lazy-load heavy components (PDF libs) so they don't bloat the initial bundle
const EstimateView = lazy(() => import('../components/EstimateView'));
const AdvancedCheckout = lazy(() => import('../components/AdvancedCheckout'));

export default function CartPage() {
    const { user } = useAuth();
    const { cart, removeFromCart, updateQuantity } = useCart();
    const [showCheckout, setShowCheckout] = React.useState(false);

    // base_price is already tax-inclusive, so subtotal = sum of base_price * qty
    const estimateSubtotal = cart?.items?.reduce((sum, item) =>
        sum + (parseFloat(item.product.base_price) * item.quantity), 0) || 0;

    // Back-calculate tax from inclusive prices (for display breakdown only)
    const totalTaxAmount = cart?.items?.reduce((total, item) => {
        const itemTotal = parseFloat(item.product.base_price) * item.quantity;
        return total + getTaxFromInclusive(itemTotal, item.product.gst_rate);
    }, 0) || 0;

    const cgst = totalTaxAmount / 2;
    const sgst = totalTaxAmount / 2;
    // Total = subtotal (tax already included, not added again)
    const estimateTotal = estimateSubtotal;

    return (
        <>
            <Suspense fallback={
                <div className="max-w-4xl mx-auto px-4 py-6 animate-pulse" aria-busy="true" aria-label="Loading estimate">
                    <div className="h-7 w-40 bg-gray-200 rounded mb-6" />
                    <div className="space-y-3">
                        {[1, 2, 3].map((i) => (
                            <div key={i} className="bg-white rounded-xl border border-gray-200 p-4 flex gap-4">
                                <div className="w-20 h-20 bg-gray-200 rounded-lg flex-shrink-0" />
                                <div className="flex-1 space-y-2">
                                    <div className="h-4 w-3/4 bg-gray-200 rounded" />
                                    <div className="h-3 w-1/3 bg-gray-200 rounded" />
                                    <div className="h-5 w-24 bg-gray-200 rounded" />
                                </div>
                                <div className="w-24 h-10 bg-gray-200 rounded-lg self-center" />
                            </div>
                        ))}
                    </div>
                    <div className="mt-6 bg-white rounded-xl border border-gray-200 p-4 space-y-3">
                        <div className="h-4 w-full bg-gray-200 rounded" />
                        <div className="h-4 w-full bg-gray-200 rounded" />
                        <div className="h-5 w-1/2 bg-gray-200 rounded ml-auto" />
                    </div>
                </div>
            }>
                <EstimateView
                    cart={cart}
                    removeFromCart={removeFromCart}
                    updateQuantity={updateQuantity}
                    subtotal={estimateSubtotal}
                    cgst={cgst}
                    sgst={sgst}
                    total={estimateTotal}
                    onCheckout={() => {
                        if (user) {
                            setShowCheckout(true);
                        } else {
                            // Will be handled by Navigate
                            window.location.href = '/login';
                        }
                    }}
                />

                {showCheckout && (
                    <AdvancedCheckout
                        cart={cart}
                        onClose={() => setShowCheckout(false)}
                        onPlaceOrder={(orderData) => {
                            console.log('Order placed:', orderData);
                            setShowCheckout(false);
                        }}
                    />
                )}
            </Suspense>
        </>
    );
}
