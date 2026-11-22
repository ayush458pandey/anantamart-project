import React from 'react';
import { Package, ChevronRight } from 'lucide-react';
import { getOptimizedImageUrl } from '../utils/imageUtils';

/**
 * SubcategorySidebar
 *
 * Zepto-style vertical subcategory list for desktop: a small thumbnail, the
 * name, and the product count, with the active row highlighted.
 *
 * Desktop only by design — the caller renders this inside a `hidden lg:block`
 * wrapper and keeps the existing tile grid for mobile, so nothing changes on
 * small screens.
 */
export default function SubcategorySidebar({
    subcategories = [],
    selectedSubcategoryId = null,
    onSelect,
    onViewAll,
    isLoading = false,
    title = 'Browse by Subcategory',
}) {
    if (isLoading) {
        return (
            <div className="w-full animate-pulse space-y-1">
                {[1, 2, 3, 4, 5, 6].map((i) => (
                    <div key={i} className="flex items-center gap-3 px-3 py-2.5">
                        <div className="w-9 h-9 rounded-lg bg-gray-100 flex-shrink-0" />
                        <div className="flex-1 space-y-1.5">
                            <div className="h-3 w-3/4 rounded bg-gray-100" />
                            <div className="h-2.5 w-10 rounded bg-gray-100" />
                        </div>
                    </div>
                ))}
            </div>
        );
    }

    if (!subcategories.length) {
        return (
            <div className="px-3 py-6 text-center">
                <Package className="w-8 h-8 text-gray-300 mx-auto mb-2" />
                <p className="text-xs text-gray-500">No subcategories</p>
            </div>
        );
    }

    return (
        <nav aria-label={title} className="w-full">
            <div className="flex items-center justify-between px-3 pb-2">
                <h3 className="text-xs font-bold uppercase tracking-wider text-gray-500">
                    {title}
                </h3>
                {onViewAll && (
                    <button
                        onClick={onViewAll}
                        className="text-[11px] font-semibold text-emerald-600 hover:text-emerald-700"
                    >
                        View All
                    </button>
                )}
            </div>

            <ul className="space-y-0.5">
                {subcategories.map((subcategory) => {
                    const isActive = String(selectedSubcategoryId) === String(subcategory.id);
                    const count = subcategory.product_count;

                    return (
                        <li key={subcategory.id}>
                            <button
                                onClick={() => onSelect?.(subcategory)}
                                aria-current={isActive ? 'true' : undefined}
                                className={`group flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left transition-colors ${
                                    isActive
                                        ? 'bg-emerald-50 text-emerald-800'
                                        : 'text-gray-700 hover:bg-gray-50'
                                }`}
                            >
                                {/* Thumbnail, falling back to an icon */}
                                <span
                                    className={`flex h-9 w-9 flex-shrink-0 items-center justify-center overflow-hidden rounded-lg border bg-white ${
                                        isActive ? 'border-emerald-200' : 'border-gray-200'
                                    }`}
                                >
                                    {subcategory.image_url ? (
                                        <img
                                            src={getOptimizedImageUrl(subcategory.image_url, { width: 72 })}
                                            alt=""
                                            width="36"
                                            height="36"
                                            className="h-full w-full object-contain p-0.5"
                                            loading="lazy"
                                            decoding="async"
                                        />
                                    ) : (
                                        <Package
                                            className={`h-4 w-4 ${
                                                isActive ? 'text-emerald-600' : 'text-gray-400'
                                            }`}
                                        />
                                    )}
                                </span>

                                <span className="min-w-0 flex-1">
                                    <span
                                        className={`block truncate text-sm ${
                                            isActive ? 'font-semibold' : 'font-medium'
                                        }`}
                                    >
                                        {subcategory.name}
                                    </span>
                                    {typeof count === 'number' && (
                                        <span className="block text-[11px] text-gray-500">
                                            {count} {count === 1 ? 'item' : 'items'}
                                        </span>
                                    )}
                                </span>

                                <ChevronRight
                                    className={`h-4 w-4 flex-shrink-0 transition-transform ${
                                        isActive
                                            ? 'text-emerald-600'
                                            : 'text-gray-300 group-hover:translate-x-0.5 group-hover:text-gray-400'
                                    }`}
                                />
                            </button>
                        </li>
                    );
                })}
            </ul>
        </nav>
    );
}
