import React from 'react';
import { X } from 'lucide-react';

/**
 * BrandFilterRow
 *
 * Horizontal, scrollable brand chips shown inside a subcategory's product view.
 * Brands used to live in the left filter sidebar; they belong with the products
 * they filter, so they render here as a compact row instead.
 */
export default function BrandFilterRow({
    brands = [],
    selectedBrands = [],
    onBrandChange,
    isLoading = false,
}) {
    if (isLoading) {
        return (
            <div className="flex gap-2 overflow-x-auto pb-2 mb-3 scrollbar-hide">
                {Array.from({ length: 6 }).map((_, i) => (
                    <div
                        key={i}
                        className="h-8 w-24 flex-shrink-0 rounded-full bg-gray-100 animate-pulse"
                    />
                ))}
            </div>
        );
    }

    const visible = brands.filter((b) => !b.is_unbranded);
    const hasUnbranded = brands.some((b) => b.is_unbranded);

    if (!visible.length && !hasUnbranded) return null;

    const chip = (label, active, onClick, key) => (
        <button
            key={key}
            onClick={onClick}
            aria-pressed={active}
            className={`flex-shrink-0 whitespace-nowrap rounded-full border px-3 py-1.5 text-xs font-medium transition-colors ${
                active
                    ? 'border-emerald-600 bg-emerald-600 text-white'
                    : 'border-gray-300 bg-white text-gray-700 hover:border-emerald-400 hover:text-emerald-700'
            }`}
        >
            {label}
        </button>
    );

    return (
        <div className="mb-3">
            <div className="flex items-center justify-between mb-2 px-1">
                <h4 className="text-xs font-bold uppercase tracking-wider text-gray-500">
                    Brands
                </h4>
                {selectedBrands.length > 0 && (
                    <button
                        onClick={() => onBrandChange?.([])}
                        className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-700 hover:text-emerald-800"
                    >
                        <X className="w-3 h-3" />
                        Clear
                    </button>
                )}
            </div>

            <div className="flex gap-2 overflow-x-auto pb-2 scrollbar-hide">
                {chip(
                    'All',
                    selectedBrands.length === 0,
                    () => onBrandChange?.([]),
                    '__all__'
                )}

                {visible.map((brand) =>
                    chip(
                        brand.name,
                        selectedBrands.includes(brand.name),
                        () => {
                            const active = selectedBrands.includes(brand.name);
                            onBrandChange?.(
                                active
                                    ? selectedBrands.filter((b) => b !== brand.name)
                                    : [...selectedBrands, brand.name]
                            );
                        },
                        brand.name
                    )
                )}

                {hasUnbranded &&
                    chip(
                        'Unbranded',
                        selectedBrands.includes('Unbranded'),
                        () => {
                            const active = selectedBrands.includes('Unbranded');
                            onBrandChange?.(
                                active
                                    ? selectedBrands.filter((b) => b !== 'Unbranded')
                                    : [...selectedBrands, 'Unbranded']
                            );
                        },
                        '__unbranded__'
                    )}
            </div>
        </div>
    );
}
