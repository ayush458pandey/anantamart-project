import { useState, useEffect, useRef, lazy, Suspense } from 'react';
import {
  X, CreditCard, Smartphone, Building2, Wallet,
  CheckCircle, MapPin, Truck, Package, AlertCircle, Plus, Loader, FileText, QrCode
} from 'lucide-react';
import { QRCodeSVG } from 'qrcode.react';
import AddressForm from './AddressForm';
import { orderService } from '../api/services/orderService';
import { addressService } from '../api/services/addressService';
import { cartService } from '../api/services/cartService';
import { getTaxFromInclusive } from '../utils/priceUtils';
import { cartLineTotal, cartSubtotal } from '../utils/cartPricing';
import { useToast } from '../context/useToast';

// Lazy-load InvoiceGenerator (pulls in heavy jsPDF/html2canvas libs)
const InvoiceGenerator = lazy(() => import('./InvoiceGenerator'));

const paymentMethods = [
  {
    id: 'upi',
    name: 'UPI Payment',
    icon: Smartphone,
    description: 'GPay, PhonePe, Paytm',
    color: 'purple'
  },
  {
    id: 'card',
    name: 'Credit/Debit Card',
    icon: CreditCard,
    description: 'Visa, Mastercard, RuPay',
    color: 'green'
  },
  {
    id: 'netbanking',
    name: 'Net Banking',
    icon: Building2,
    description: 'All major banks',
    color: 'indigo'
  },
  {
    id: 'qr-scan',
    name: 'Scan & Pay (UPI QR)',
    icon: QrCode,
    description: 'Scan QR with any UPI app',
    color: 'blue'
  },
  {
    id: 'advance',
    name: 'Advance Payment (Direct)',
    icon: Wallet,
    description: 'Manual advance payment',
    color: 'emerald'
  }
];

const deliveryOptions = [
  {
    id: 'express',
    name: 'Express Delivery',
    duration: '1-2 days',
    cost: 150,
    icon: '⚡'
  },
  {
    id: 'standard',
    name: 'Standard Delivery',
    duration: '3-5 days',
    cost: 50,
    icon: '📦'
  },
  {
    id: 'scheduled',
    name: 'Scheduled Delivery',
    duration: 'Choose date',
    cost: 0,
    icon: '📅'
  }
];

// Helper function to load Razorpay script
const loadRazorpay = (src) => {
  return new Promise((resolve) => {
    if (window.Razorpay) {
      resolve(true);
      return;
    }

    const script = document.createElement("script");
    script.src = src;
    script.onload = () => resolve(true);
    script.onerror = () => resolve(false);
    document.body.appendChild(script);
  });
};

export default function AdvancedCheckout({ cart, onClose }) {
  const toast = useToast();
  const [step, setStep] = useState(1);
  const [selectedPayment, setSelectedPayment] = useState(null);
  const [selectedDelivery, setSelectedDelivery] = useState('standard');

  // Address State
  const [addresses, setAddresses] = useState([]);
  const [selectedAddress, setSelectedAddress] = useState(null);
  const [showAddressForm, setShowAddressForm] = useState(false);
  const [loadingAddresses, setLoadingAddresses] = useState(true);

  const [scheduledDate, setScheduledDate] = useState('');
  const [orderPlaced, setOrderPlaced] = useState(false);
  const [showInvoice, setShowInvoice] = useState(false);
  const [completedOrder, setCompletedOrder] = useState(null);
  const [isProcessing, setIsProcessing] = useState(false);
  const [stockWarning, setStockWarning] = useState(null); // {items: [...], addressObj}
  const [utrNumber, setUtrNumber] = useState('');

  // Stable idempotency key for this checkout session (prevents duplicate orders on retry)
  const idempotencyKeyRef = useRef(
    `${Date.now()}-${Math.random().toString(36).slice(2, 11)}`
  );

  // UPI QR config
  const UPI_ID = import.meta.env.VITE_UPI_ID || '125008896654@cnrb';
  const UPI_NAME = 'Ananta Mart';

  // Load Addresses on Mount
  useEffect(() => {
    loadAddresses();
  }, []);

  const loadAddresses = async () => {
    try {
      const data = await addressService.getAddresses();

      let addressList = [];

      // CHECK 1: Is the data inside a "results" wrapper? (This is your case)
      if (data.results && Array.isArray(data.results)) {
        addressList = data.results;
      }
      // CHECK 2: Is the data just a plain array?
      else if (Array.isArray(data)) {
        addressList = data;
      }
      else {
        console.error("API returned unexpected format:", data);
        setAddresses([]);
        return;
      }

      // Success! Update the UI
      setAddresses(addressList);

      // Auto-select the first address
      if (addressList.length > 0) {
        const defaultAddr = addressList.find(a => a.is_default) || addressList[0];
        if (defaultAddr) setSelectedAddress(defaultAddr.id);
      }

    } catch (err) {
      console.error("Failed to load addresses", err);
      // Optional: Handle session expiry
      if (err.response && (err.response.status === 401 || err.response.status === 403)) {
        // alert("Your session has expired."); 
      }
    } finally {
      setLoadingAddresses(false);
    }
  };

  // Calculate pricing (prices are already INCLUSIVE of GST).
  // Use the per-line price so a variant is charged its own amount rather than
  // the parent product's price.
  const subtotal = cartSubtotal(cart);

  // 2. Discount logic (applied on inclusive subtotal)
  const isDiscountApplicable = subtotal > 10000;
  const discount = isDiscountApplicable ? subtotal * 0.1 : 0;
  const subtotalAfterDiscount = subtotal - discount;

  // 3. Delivery
  const deliveryCost = deliveryOptions.find(d => d.id === selectedDelivery)?.cost || 0;
  const deliveryCharges = subtotal > 5000 ? 0 : deliveryCost;

  // 4. Back-calculate tax from inclusive prices (for display breakdown only)
  const totalTaxAmount = cart?.items?.reduce((acc, item) => {
    const itemTotal = cartLineTotal(item);
    const taxableTotal = isDiscountApplicable ? itemTotal * 0.9 : itemTotal;
    return acc + getTaxFromInclusive(taxableTotal, item.product.gst_rate);
  }, 0) || 0;

  const cgst = totalTaxAmount / 2;
  const sgst = totalTaxAmount / 2;
  const igst = 0;
  const isInterState = false;

  // 5. Final Total = inclusive subtotal after discount + delivery (tax already in subtotal)
  const total = subtotalAfterDiscount + deliveryCharges;

  // Place Final Order Function
  const placeFinalOrder = async (addressObj, paymentStatus, paymentDetails = {}, allowBackorder = false) => {
    try {
      setIsProcessing(true);
      // Prices are computed server-side from the cart lines; only the
      // non-price fields are sent.
      const orderPayload = {
        items: cart.items.map(item => ({
          product_id: item.product.id,
          quantity: item.quantity,
          variant: item.variant,
          variant_id: item.variant_ref?.id || null
        })),
        payment_method: allowBackorder ? 'advance' : selectedPayment,
        delivery_option: deliveryOptions.find(d => d.id === selectedDelivery)?.name,
        delivery_address: `${addressObj.name}, ${addressObj.street_address}, ${addressObj.city} - ${addressObj.pincode}`,
        scheduled_date: scheduledDate || null,
        transaction_id: paymentDetails.razorpay_payment_id || null,
        buyer_state: addressObj.state || '',
        buyer_gstin: addressObj.gstin || '',
        buyer_business_name: addressObj.business_name || '',
        allow_backorder: allowBackorder
      };

      // 1. Create the Order (with stable idempotency key to prevent duplicates on retry)
      const createdOrder = await orderService.createOrder(orderPayload, idempotencyKeyRef.current);

      // 2. 🟢 CLEAR THE CART (This was missing)
      // We wait for this to finish so the UI updates correctly
      await cartService.clearCart();

      // 3. Show Success Screen — use the server's authoritative totals.
      setCompletedOrder({
        ...createdOrder,
        delivery_address: addressObj,
        pricing: {
          subtotal: parseFloat(createdOrder.subtotal) || 0,
          discount: parseFloat(createdOrder.discount) || 0,
          cgst: parseFloat(createdOrder.cgst) || 0,
          sgst: parseFloat(createdOrder.sgst) || 0,
          igst: parseFloat(createdOrder.igst) || 0,
          delivery: parseFloat(createdOrder.delivery_charges) || 0,
          total: parseFloat(createdOrder.total) || 0,
        }
      });
      setOrderPlaced(true);

    } catch (err) {
      console.error("Order processing error:", err);
      const serverError = err.response?.data?.error || err.message;
      toast.error("Failed to save order: " + serverError);
    } finally {
      setIsProcessing(false);
    }
  };

  // 👇 ADD THIS FUNCTION (It was missing)
  const handleSaveAddress = async (newAddressData) => {
    try {
      setIsProcessing(true);
      const savedAddress = await addressService.addAddress(newAddressData);

      setAddresses((prev) => [...prev, savedAddress]);
      setSelectedAddress(savedAddress.id);
      setShowAddressForm(false);
    } catch (error) {
      console.error("Failed to save address:", error);
      toast.error("Failed to add address. Please try again.");
    } finally {
      setIsProcessing(false);
    }
  };

  // Handle Place Order
  const handlePlaceOrder = async () => {
    if (!selectedPayment || !selectedAddress) {
      toast.error('Please select a payment method and address');
      return;
    }

    setIsProcessing(true);

    // Safety check for address
    const addressObj = addresses.find(a => a.id === selectedAddress);
    if (!addressObj) {
      toast.error("Selected address is invalid. Please select again.");
      setIsProcessing(false);
      return;
    }

    try {
      // STEP 0: Validate stock BEFORE initiating any payment
      const stockCheckItems = cart.items.map(item => ({
        product_id: item.product.id,
        quantity: item.quantity
      }));

      try {
        await orderService.validateStock(stockCheckItems);
      } catch (stockErr) {
        const stockData = stockErr.response?.data || {};
        // Show stock warning dialog with option to proceed via advance payment
        setStockWarning({
          items: stockData.out_of_stock || [],
          message: stockData.error || 'Some items are out of stock',
          addressObj: addressObj
        });
        setIsProcessing(false);
        return;
      }

      // 1. Manual Advance (Bank Transfer) - Skip Razorpay, require UTR
      if (selectedPayment === 'advance') {
        if (!utrNumber.trim()) {
          toast.error('Please enter the UTR / Transaction Reference after making payment');
          setIsProcessing(false);
          return;
        }
        await placeFinalOrder(addressObj, 'Pending', { razorpay_payment_id: utrNumber.trim() });
        return;
      }

      // 1b. QR Scan Payment - Skip Razorpay, use UTR
      if (selectedPayment === 'qr-scan') {
        if (!utrNumber.trim()) {
          toast.error('Please enter the UTR / Transaction ID after making payment');
          setIsProcessing(false);
          return;
        }
        await placeFinalOrder(addressObj, 'Pending', { razorpay_payment_id: utrNumber.trim() });
        return;
      }

      // 2. Gateway Payments (UPI, Card, Netbanking)
      const res = await loadRazorpay("https://checkout.razorpay.com/v1/checkout.js");
      if (!res) {
        toast.error("Razorpay SDK failed to load. Are you online?");
        setIsProcessing(false);
        return;
      }

      const orderData = await orderService.createPaymentOrder({
        delivery_option: deliveryOptions.find(d => d.id === selectedDelivery)?.name,
        buyer_state: addressObj.state || '',
      });
      if (orderData.error) throw new Error(orderData.error);

      const options = {
        key: orderData.key_id,
        amount: orderData.amount,
        currency: "INR",
        name: "Ananta Mart",
        description: "Payment for Order",
        order_id: orderData.order_id,
        handler: async function (response) {
          await orderService.verifyRazorpayPayment({
            razorpay_order_id: response.razorpay_order_id,
            razorpay_payment_id: response.razorpay_payment_id,
            razorpay_signature: response.razorpay_signature
          });
          await placeFinalOrder(addressObj, 'Paid', response);
        },
        prefill: {
          contact: addressObj.phone_number
        },
        modal: {
          ondismiss: function () {
            setIsProcessing(false);
          }
        },
        theme: { color: "#10b981" }
      };

      const paymentObject = new window.Razorpay(options);
      paymentObject.open();
      setIsProcessing(false);

    } catch (error) {
      console.error("Payment Error:", error);
      toast.error("Payment failed: " + error.message);
      setIsProcessing(false);
    }
  };

  if (orderPlaced) {
    return (
      <>
        <div className="fixed inset-0 bg-black bg-opacity-50 z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl max-w-md w-full p-8 text-center animate-scale-in">
            <div className="w-20 h-20 bg-green-100 rounded-full flex items-center justify-center mx-auto mb-4">
              <CheckCircle className="w-12 h-12 text-green-600" />
            </div>
            <h2 className="text-2xl font-bold text-gray-800 mb-2">Order Placed Successfully!</h2>
            <p className="text-gray-600 mb-2">
              Order ID: <span className="font-bold">{completedOrder?.order_number || '#ORD' + Date.now().toString().slice(-8)}</span>
            </p>
            <p className="text-sm text-gray-500 mb-6">
              Total Amount: <span className="font-bold text-emerald-600">₹{total.toFixed(2)}</span>
            </p>
            {completedOrder?.is_backorder && (
              <p className="text-sm text-amber-600 mb-4">
                Some items are made to order — expected delivery in 7 days.
              </p>
            )}
            <p className="text-sm text-gray-600 mb-6">
              You will receive order confirmation via email and SMS shortly.
            </p>

            <div className="flex gap-3">
              <button
                onClick={() => setShowInvoice(true)}
                className="flex-1 bg-blue-600 text-white font-bold py-3 rounded-lg hover:bg-blue-700 flex items-center justify-center gap-2"
              >
                <FileText className="w-5 h-5" />
                View Invoice
              </button>
              <button
                onClick={() => {
                  // 🟢 Force a redirect to Home, which reloads the cart data
                  window.location.href = '/';
                }}
                className="flex-1 bg-emerald-600 text-white font-bold py-3 rounded-lg hover:bg-emerald-700"
              >
                Continue Shopping
              </button>
            </div>
          </div>
        </div>

        {showInvoice && completedOrder && (
          <Suspense fallback={null}>
            <InvoiceGenerator
              orderData={completedOrder}
              onClose={() => {
                setShowInvoice(false);
                onClose();
              }}
            />
          </Suspense>
        )}
      </>
    );
  }

  return (
    <div className="fixed inset-0 bg-black bg-opacity-50 z-50 overflow-y-auto">
      <div className="min-h-screen p-4 flex items-center justify-center">
        <div className="bg-white rounded-xl max-w-4xl w-full max-h-[90vh] overflow-y-auto flex flex-col">
          {/* Header */}
          <div className="sticky top-0 bg-white border-b p-4 flex items-center justify-between z-10 rounded-t-xl">
            <div>
              <h2 className="text-2xl font-bold">Checkout </h2>
              <p className="text-sm text-gray-600">Complete your order</p>
            </div>
            <button onClick={onClose} className="p-2 hover:bg-gray-100 rounded-lg">
              <X className="w-6 h-6" />
            </button>
          </div>

          <div className="p-6">
            {/* Step Indicator */}
            <div className="flex items-center justify-center mb-8">
              <StepIndicator step={1} current={step} label="Delivery" />
              <div className="w-12 h-1 bg-gray-200 mx-2"></div>
              <StepIndicator step={2} current={step} label="Payment" />
              <div className="w-12 h-1 bg-gray-200 mx-2"></div>
              <StepIndicator step={3} current={step} label="Review" />
            </div>

            {/* Step 1: Delivery */}
            {step === 1 && (
              <div className="space-y-6">
                {/* Delivery Address */}
                <div>
                  <div className="flex justify-between items-center mb-3">
                    <h3 className="text-lg font-bold flex items-center gap-2">
                      <MapPin className="w-5 h-5 text-emerald-600" />
                      Delivery Address
                    </h3>
                    <button
                      onClick={() => setShowAddressForm(true)}
                      className="text-sm text-emerald-600 font-bold flex items-center gap-1 hover:bg-emerald-50 px-3 py-1.5 rounded-lg transition-colors"
                    >
                      <Plus className="w-4 h-4" /> Add New
                    </button>
                  </div>

                  {loadingAddresses ? (
                    <div className="flex items-center justify-center py-8 text-gray-500">
                      <Loader className="w-5 h-5 animate-spin mr-2" /> Loading addresses...
                    </div>
                  ) : addresses.length === 0 ? (
                    <div className="text-center py-8 bg-gray-50 rounded-xl border border-dashed border-gray-300">
                      <p className="text-gray-500 mb-2">No addresses found.</p>
                      <button onClick={() => setShowAddressForm(true)} className="text-emerald-600 font-bold hover:underline">
                        Add your first address
                      </button>
                    </div>
                  ) : (
                    <div className="space-y-3">
                      {addresses.map((address) => (
                        <label
                          key={address.id}
                          className={`block p-4 border-2 rounded-lg cursor-pointer transition-all ${selectedAddress === address.id
                            ? 'border-emerald-600 bg-emerald-50'
                            : 'border-gray-200 hover:border-emerald-300'
                            }`}
                        >
                          <input
                            type="radio"
                            name="address"
                            checked={selectedAddress === address.id}
                            onChange={() => setSelectedAddress(address.id)}
                            className="hidden"
                          />
                          <div className="flex items-start gap-3">
                            <div className={`w-5 h-5 rounded-full border-2 flex items-center justify-center flex-shrink-0 mt-0.5 ${selectedAddress === address.id
                              ? 'border-emerald-600 bg-emerald-600'
                              : 'border-gray-300'
                              }`}>
                              {selectedAddress === address.id && (
                                <div className="w-2 h-2 bg-white rounded-full"></div>
                              )}
                            </div>
                            <div className="flex-1">
                              <div className="flex items-center gap-2 mb-1">
                                <span className="font-bold text-gray-800">{address.name}</span>
                                <span className="text-xs bg-gray-100 px-2 py-1 rounded-full text-gray-600 uppercase">
                                  {address.address_type}
                                </span>
                              </div>
                              <p className="text-sm text-gray-600 mb-1">
                                {address.street_address}, {address.city}, {address.state} - {address.pincode}
                              </p>
                              <p className="text-xs text-gray-500">Phone: {address.phone_number}</p>
                            </div>
                          </div>
                        </label>
                      ))}
                    </div>
                  )}
                </div>

                {/* Delivery Options */}
                <div>
                  <h3 className="text-lg font-bold mb-3 flex items-center gap-2">
                    <Truck className="w-5 h-5 text-emerald-600" />
                    Delivery Options
                  </h3>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                    {deliveryOptions.map((option) => (
                      <label
                        key={option.id}
                        className={`block p-4 border-2 rounded-lg cursor-pointer transition-all ${selectedDelivery === option.id
                          ? 'border-emerald-600 bg-emerald-50'
                          : 'border-gray-200 hover:border-emerald-300'
                          }`}
                      >
                        <input
                          type="radio"
                          name="delivery"
                          checked={selectedDelivery === option.id}
                          onChange={() => setSelectedDelivery(option.id)}
                          className="hidden"
                        />
                        <div className="text-center">
                          <div className="text-3xl mb-2">{option.icon}</div>
                          <div className="font-bold text-gray-800 mb-1">{option.name}</div>
                          <div className="text-sm text-gray-600 mb-2">{option.duration}</div>
                          <div className="font-bold text-emerald-600">
                            {option.cost === 0 ? 'FREE' : `₹${option.cost}`}
                          </div>
                        </div>
                      </label>
                    ))}
                  </div>

                  {selectedDelivery === 'scheduled' && (
                    <div className="mt-4">
                      <label className="block text-sm font-medium text-gray-700 mb-2">
                        Select Delivery Date
                      </label>
                      <input
                        type="date"
                        value={scheduledDate}
                        onChange={(e) => setScheduledDate(e.target.value)}
                        min={new Date().toISOString().split('T')[0]}
                        className="w-full px-4 py-3 border-2 border-gray-200 rounded-lg focus:border-emerald-600 focus:outline-none"
                      />
                    </div>
                  )}
                </div>

                <button
                  onClick={() => setStep(2)}
                  className="w-full bg-emerald-600 text-white font-bold py-3 rounded-lg hover:bg-emerald-700"
                >
                  Continue to Payment
                </button>
              </div>
            )}

            {/* Step 2: Payment */}
            {step === 2 && (
              <div className="space-y-6">
                <h3 className="text-lg font-bold mb-3 flex items-center gap-2">
                  <CreditCard className="w-5 h-5 text-emerald-600" />
                  Select Payment Method
                </h3>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {paymentMethods.map((method) => {
                    const Icon = method.icon;
                    return (
                      <label
                        key={method.id}
                        className={`block p-4 border-2 rounded-lg cursor-pointer transition-all ${selectedPayment === method.id
                          ? 'border-emerald-600 bg-emerald-50'
                          : 'border-gray-200 hover:border-emerald-300'
                          }`}
                      >
                        <input
                          type="radio"
                          name="payment"
                          checked={selectedPayment === method.id}
                          onChange={() => setSelectedPayment(method.id)}
                          className="hidden"
                        />
                        <div className="flex items-start gap-3">
                          <div className={`p-3 rounded-lg ${selectedPayment === method.id
                            ? 'bg-emerald-600 text-white'
                            : 'bg-gray-100 text-gray-600'
                            }`}>
                            <Icon className="w-6 h-6" />
                          </div>
                          <div className="flex-1">
                            <div className="font-bold text-gray-800 mb-1">{method.name}</div>
                            <div className="text-sm text-gray-600">{method.description}</div>
                          </div>
                          <div className={`w-5 h-5 rounded-full border-2 flex items-center justify-center flex-shrink-0 ${selectedPayment === method.id
                            ? 'border-emerald-600 bg-emerald-600'
                            : 'border-gray-300'
                            }`}>
                            {selectedPayment === method.id && (
                              <div className="w-2 h-2 bg-white rounded-full"></div>
                            )}
                          </div>
                        </div>
                      </label>
                    );
                  })}
                </div>

                <div className="flex gap-3">
                  <button
                    onClick={() => setStep(1)}
                    className="flex-1 bg-gray-100 text-gray-700 font-bold py-3 rounded-lg hover:bg-gray-200"
                  >
                    Back
                  </button>
                  <button
                    onClick={() => setStep(3)}
                    disabled={!selectedPayment}
                    className="flex-1 bg-emerald-600 text-white font-bold py-3 rounded-lg hover:bg-emerald-700 disabled:bg-gray-300 disabled:cursor-not-allowed"
                  >
                    Review Order
                  </button>
                </div>
              </div>
            )}

            {/* Step 3: Review & Place Order */}
            {step === 3 && (
              <div className="space-y-6">
                {/* Order Summary */}
                <div className="bg-gray-50 rounded-lg p-4">
                  <h3 className="font-bold text-lg mb-4">Order Summary</h3>
                  <div className="space-y-3">
                    {cart.items.map((item) => (
                      <div key={item.id} className="flex items-center gap-3 pb-3 border-b border-gray-200 last:border-0">
                        <div className="w-16 h-16 bg-white rounded-lg flex items-center justify-center">
                          <Package className="w-8 h-8 text-gray-400" />
                        </div>
                        <div className="flex-1">
                          <div className="font-bold text-sm">
                            {item.product.name}
                            {item.variant && (
                              <span className="ml-1 text-emerald-600 text-xs font-normal">
                                ({item.variant})
                              </span>
                            )}
                          </div>
                          <div className="text-xs text-gray-500">Qty: {item.quantity}</div>
                        </div>
                        <div className="font-bold">₹{parseFloat(item.total_price).toFixed(2)}</div>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Price Breakdown */}
                <div className="bg-emerald-50 rounded-lg p-6">
                  <h3 className="font-bold text-lg mb-4">Price Details</h3>
                  <div className="space-y-2 text-sm">
                    <div className="flex justify-between">
                      <span className="text-gray-700">Subtotal ({cart.items.length} items):</span>
                      <span className="font-semibold">₹{subtotal.toFixed(2)}</span>
                    </div>

                    {discount > 0 && (
                      <div className="flex justify-between text-green-600">
                        <span>Discount (10% on orders &gt; ₹10,000):</span>
                        <span className="font-semibold">-₹{discount.toFixed(2)}</span>
                      </div>
                    )}

                    <div className="flex justify-between">
                      <span className="text-gray-700">CGST:</span>
                      <span className="font-semibold">₹{cgst.toFixed(2)}</span>
                    </div>

                    <div className="flex justify-between">
                      <span className="text-gray-700">SGST (9%):</span>
                      <span className="font-semibold">₹{sgst.toFixed(2)}</span>
                    </div>

                    {isInterState && (
                      <div className="flex justify-between">
                        <span className="text-gray-700">IGST:</span>
                        <span className="font-semibold">₹{igst.toFixed(2)}</span>
                      </div>
                    )}

                    <div className="flex justify-between">
                      <span className="text-gray-700">Delivery Charges:</span>
                      <span className={`font-semibold ${deliveryCharges === 0 ? 'text-green-600' : ''}`}>
                        {deliveryCharges === 0 ? 'FREE' : `₹${deliveryCharges.toFixed(2)}`}
                      </span>
                    </div>

                    {subtotal > 5000 && deliveryCost > 0 && (
                      <div className="text-xs text-green-600">
                        <AlertCircle className="w-3 h-3 inline mr-1" />
                        Free delivery on orders above ₹5,000
                      </div>
                    )}

                    <div className="flex justify-between text-xl font-bold text-emerald-600 border-t-2 border-emerald-600 pt-3 mt-3">
                      <span>Total Amount:</span>
                      <span>₹{total.toFixed(2)}</span>
                    </div>

                    <div className="text-xs text-gray-600 text-center mt-2">
                      (Total GST: ₹{(cgst + sgst).toFixed(2)})
                    </div>
                  </div>
                </div>

                {/* Delivery & Payment Info */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div className="bg-gray-50 rounded-lg p-4">
                    <h4 className="font-bold mb-2 text-sm">Delivery Address</h4>
                    {selectedAddress && addresses.length > 0 && (
                      <>
                        <p className="text-sm text-gray-700">{addresses.find(a => a.id === selectedAddress)?.name}</p>
                        <p className="text-xs text-gray-600">{addresses.find(a => a.id === selectedAddress)?.city}</p>
                      </>
                    )}
                  </div>
                  <div className="bg-gray-50 rounded-lg p-4">
                    <h4 className="font-bold mb-2 text-sm">Payment Method</h4>
                    <p className="text-sm text-gray-700">
                      {paymentMethods.find(m => m.id === selectedPayment)?.name}
                    </p>
                    <p className="text-xs text-gray-600">
                      {deliveryOptions.find(d => d.id === selectedDelivery)?.name} • {deliveryOptions.find(d => d.id === selectedDelivery)?.duration}
                    </p>
                  </div>
                </div>

                {/* QR Code Payment Section */}
                {selectedPayment === 'qr-scan' && (
                  <div className="bg-blue-50 border-2 border-blue-200 rounded-xl p-5 text-center">
                    <h3 className="font-bold text-lg mb-1">Scan & Pay ₹{total.toFixed(2)}</h3>
                    <p className="text-sm text-gray-600 mb-4">Scan with any UPI app (GPay, PhonePe, Paytm)</p>
                    <div className="inline-block bg-white p-4 rounded-xl shadow-md mb-4">
                      <QRCodeSVG
                        value={`upi://pay?pa=${UPI_ID}&pn=${encodeURIComponent(UPI_NAME)}&am=${total.toFixed(2)}&cu=INR&tn=${encodeURIComponent('Order Payment - Ananta Mart')}`}
                        size={200}
                        level="H"
                      />
                    </div>
                    <p className="text-xs text-gray-500 mb-3">UPI ID: {UPI_ID}</p>
                    <div className="max-w-sm mx-auto">
                      <label className="block text-sm font-bold text-gray-700 mb-1 text-left">UTR / Transaction ID</label>
                      <input
                        type="text"
                        value={utrNumber}
                        onChange={(e) => setUtrNumber(e.target.value)}
                        placeholder="Enter UTR after payment"
                        className="w-full px-4 py-3 border-2 border-gray-200 rounded-lg focus:border-blue-500 focus:outline-none text-center text-lg tracking-wider"
                      />
                      <p className="text-xs text-gray-400 mt-1">Find the UTR in your payment app's transaction details</p>
                      {utrNumber.trim() && (
                        <a
                          href={`https://wa.me/916291467226?text=${encodeURIComponent(`Payment Confirmation - Ananta Mart\n\nUTR: ${utrNumber}\nAmount: ₹${total.toFixed(2)}\nMethod: UPI QR Scan\nItems: ${cart?.items?.map(i => i.product?.name).join(', ') || 'N/A'}`)}`}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="mt-3 w-full bg-green-600 text-white font-bold py-2.5 rounded-lg hover:bg-green-700 flex items-center justify-center gap-2 text-sm"
                        >
                          <svg className="w-5 h-5" viewBox="0 0 24 24" fill="currentColor"><path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347z"/><path d="M12 0C5.373 0 0 5.373 0 12c0 2.625.846 5.059 2.284 7.034L.789 23.492a.5.5 0 00.611.611l4.458-1.495A11.943 11.943 0 0012 24c6.627 0 12-5.373 12-12S18.627 0 12 0zm0 22c-2.347 0-4.518-.809-6.235-2.163l-.436-.348-2.648.888.888-2.648-.348-.436A9.935 9.935 0 012 12C2 6.477 6.477 2 12 2s10 4.477 10 10-4.477 10-10 10z"/></svg>
                          Share UTR on WhatsApp
                        </a>
                      )}
                    </div>
                  </div>
                )}

                {/* Bank Transfer / Advance Payment Section */}
                {selectedPayment === 'advance' && (
                  <div className="bg-indigo-50 border-2 border-indigo-200 rounded-xl p-5">
                    <h3 className="font-bold text-lg mb-3">Bank Transfer (NEFT / RTGS)</h3>
                    <p className="text-sm text-gray-600 mb-4">Transfer ₹{total.toFixed(2)} to the account below:</p>
                    <div className="bg-white rounded-lg p-4 mb-4 text-sm space-y-1.5">
                      <p><span className="font-semibold text-gray-700">Bank:</span> Canara Bank</p>
                      <p><span className="font-semibold text-gray-700">Branch:</span> Strand Road, Kolkata</p>
                      <p><span className="font-semibold text-gray-700">Account Name:</span> Tailoring Mart</p>
                      <p><span className="font-semibold text-gray-700">Account No:</span> <span className="font-mono tracking-wider">125008896654</span></p>
                      <p><span className="font-semibold text-gray-700">IFSC Code:</span> <span className="font-mono tracking-wider">CNRB0000303</span></p>
                    </div>
                    <div className="max-w-sm mx-auto">
                      <label className="block text-sm font-bold text-gray-700 mb-1 text-left">UTR / Transaction Reference *</label>
                      <input
                        type="text"
                        value={utrNumber}
                        onChange={(e) => setUtrNumber(e.target.value)}
                        placeholder="Enter UTR after bank transfer"
                        className="w-full px-4 py-3 border-2 border-gray-200 rounded-lg focus:border-indigo-500 focus:outline-none text-center text-lg tracking-wider"
                      />
                      <p className="text-xs text-gray-400 mt-1">Find the UTR in your bank statement or net banking receipt</p>
                      {utrNumber.trim() && (
                        <a
                          href={`https://wa.me/916291467226?text=${encodeURIComponent(`Payment Confirmation - Ananta Mart\n\nUTR: ${utrNumber}\nAmount: ₹${total.toFixed(2)}\nMethod: Bank Transfer (NEFT/RTGS)\nItems: ${cart?.items?.map(i => i.product?.name).join(', ') || 'N/A'}`)}`}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="mt-3 w-full bg-green-600 text-white font-bold py-2.5 rounded-lg hover:bg-green-700 flex items-center justify-center gap-2 text-sm"
                        >
                          <svg className="w-5 h-5" viewBox="0 0 24 24" fill="currentColor"><path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347z"/><path d="M12 0C5.373 0 0 5.373 0 12c0 2.625.846 5.059 2.284 7.034L.789 23.492a.5.5 0 00.611.611l4.458-1.495A11.943 11.943 0 0012 24c6.627 0 12-5.373 12-12S18.627 0 12 0zm0 22c-2.347 0-4.518-.809-6.235-2.163l-.436-.348-2.648.888.888-2.648-.348-.436A9.935 9.935 0 012 12C2 6.477 6.477 2 12 2s10 4.477 10 10-4.477 10-10 10z"/></svg>
                          Share UTR on WhatsApp
                        </a>
                      )}
                    </div>
                  </div>
                )}
                <div className="flex gap-3">
                  <button
                    onClick={() => setStep(2)}
                    className="flex-1 bg-gray-100 text-gray-700 font-bold py-3 rounded-lg hover:bg-gray-200"
                    disabled={isProcessing}
                  >
                    Back
                  </button>
                  <button
                    onClick={handlePlaceOrder}
                    disabled={isProcessing}
                    className="flex-1 bg-emerald-600 text-white font-bold py-3 rounded-lg hover:bg-emerald-700 flex items-center justify-center gap-2 disabled:bg-gray-300 disabled:cursor-not-allowed"
                  >
                    {isProcessing ? (
                      <>
                        <div className="animate-spin rounded-full h-5 w-5 border-b-2 border-white"></div>
                        Processing...
                      </>
                    ) : (
                      <>
                        <CheckCircle className="w-5 h-5" />
                        Place Order
                      </>
                    )}
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Address Form Modal */}
      {showAddressForm && (
        <AddressForm
          onCancel={() => setShowAddressForm(false)}
          onSave={handleSaveAddress}
        />
      )}

      {/* Stock Warning Modal */}
      {stockWarning && (
        <div className="fixed inset-0 bg-black bg-opacity-60 z-[60] flex items-center justify-center p-4">
          <div className="bg-white rounded-xl max-w-md w-full p-6 animate-scale-in">
            <div className="flex items-center gap-3 mb-4">
              <div className="w-12 h-12 bg-amber-100 rounded-full flex items-center justify-center">
                <AlertCircle className="w-7 h-7 text-amber-600" />
              </div>
              <div>
                <h3 className="text-lg font-bold text-gray-800">Item Unavailable</h3>
                <p className="text-sm text-gray-500">Some items in your cart are no longer available</p>
              </div>
            </div>

            <div className="bg-amber-50 border border-amber-200 rounded-lg p-3 mb-4">
              {stockWarning.items.map((item, idx) => (
                <div key={idx} className="flex justify-between text-sm py-1">
                  <span className="text-gray-700 font-medium">{item.name}</span>
                  <span className="text-amber-700">
                    Available: {item.available} / Requested: {item.requested}
                  </span>
                </div>
              ))}
            </div>

            <p className="text-sm text-gray-600 mb-5">
              Would you like to place this order as an <strong>Advance Payment</strong>?
              The items will be delivered once they are back in stock.
            </p>

            <div className="flex gap-3">
              <button
                onClick={() => setStockWarning(null)}
                className="flex-1 bg-gray-100 text-gray-700 font-bold py-3 rounded-lg hover:bg-gray-200"
              >
                Cancel
              </button>
              <button
                onClick={async () => {
                  const addr = stockWarning.addressObj;
                  setStockWarning(null);
                  setIsProcessing(true);

                  try {
                    // Load Razorpay
                    const loaded = await loadRazorpay("https://checkout.razorpay.com/v1/checkout.js");
                    if (!loaded) {
                      toast.error("Razorpay SDK failed to load. Are you online?");
                      setIsProcessing(false);
                      return;
                    }

                    const orderData = await orderService.createPaymentOrder({
                      delivery_option: deliveryOptions.find(d => d.id === selectedDelivery)?.name,
                      buyer_state: addr.state || '',
                    });
                    if (orderData.error) throw new Error(orderData.error);

                    // Open Razorpay payment
                    const options = {
                      key: orderData.key_id,
                      amount: orderData.amount,
                      currency: "INR",
                      name: "Ananta Mart",
                      description: "Advance Payment for Order",
                      order_id: orderData.order_id,
                      handler: async function (response) {
                        // Payment successful — now create backorder
                        await orderService.verifyRazorpayPayment({
                          razorpay_order_id: response.razorpay_order_id,
                          razorpay_payment_id: response.razorpay_payment_id,
                          razorpay_signature: response.razorpay_signature
                        });
                        await placeFinalOrder(addr, 'Paid', response, true);
                      },
                      prefill: { contact: addr.phone_number },
                      modal: {
                        ondismiss: function () {
                          setIsProcessing(false);
                        }
                      },
                      theme: { color: "#10b981" }
                    };

                    const paymentObject = new window.Razorpay(options);
                    paymentObject.open();
                    setIsProcessing(false);

                  } catch (error) {
                    console.error("Advance Payment Error:", error);
                    toast.error("Payment failed: " + error.message);
                    setIsProcessing(false);
                  }
                }}
                disabled={isProcessing}
                className="flex-1 bg-emerald-600 text-white font-bold py-3 rounded-lg hover:bg-emerald-700 flex items-center justify-center gap-2"
              >
                <Wallet className="w-5 h-5" />
                Advance Payment
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

// Step Indicator Component
function StepIndicator({ step, current, label }) {
  const isActive = step === current;
  const isCompleted = step < current;

  return (
    <div className="flex flex-col items-center">
      <div className={`w-10 h-10 rounded-full flex items-center justify-center font-bold transition-all ${isActive
        ? 'bg-emerald-600 text-white'
        : isCompleted
          ? 'bg-emerald-100 text-emerald-600'
          : 'bg-gray-200 text-gray-500'
        }`}>
        {isCompleted ? <CheckCircle className="w-6 h-6" /> : step}
      </div>
      <span className="text-xs mt-1 font-medium text-gray-600">{label}</span>
    </div>
  );
}
