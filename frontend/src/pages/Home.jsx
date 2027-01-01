import React, { lazy, Suspense, useState, useEffect, useMemo } from 'react';
import { createPortal } from 'react-dom';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
    Search, Package,
    Coffee, Utensils, Droplet, Briefcase, Shirt, Home as HomeIcon, Store,
    ShoppingBag, Box, Tag, Grid, Layers, ChevronRight, ChevronDown, ChevronUp, Filter as FilterIcon, HeartPulse,
    Sparkles, Scissors, Pencil, Plug, Gift, PartyPopper, Wrench, Factory, Baby, ToyBrick
} from 'lucide-react';

import { useProducts } from '../hooks/useProducts';
import { useCart } from '../context/useCart';

import ProductCard from '../components/ProductCard';

import SubcategoryGrid from '../components/SubcategoryGrid';
import BrandGrid from '../components/BrandGrid';
import FilterSidebar from '../components/FilterSidebar';
import { productService } from '../api/services/productService';
import CategoryDirectory from '../components/CategoryDirectory';
import TagDirectory from '../components/TagDirectory';
import TagSidebar from '../components/TagSidebar';
import { UNTAGGED_TAG_ID } from '../utils/tagConstants';
import { getOptimizedImageUrl } from '../utils/imageUtils';
import { loadBrowseState, saveBrowseState, BROWSE_RESET_EVENT } from '../utils/browseState';

import '../index.css';

const AllBrands = lazy(() => import('../components/AllBrands'));
const BrandPage = lazy(() => import('../components/BrandPage'));

const ViewFallback = () => (
    <div className="min-h-[45vh] flex items-center justify-center">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-emerald-600"></div>
    </div>
);

// --- HELPER FUNCTIONS ---
// Ordered most-specific first: "sewing machine parts" must not fall through
// to the generic "machine" bucket, and "kids care" must not hit "care".
const CATEGORY_ICON_RULES = [
    ['cosmetic', Sparkles], ['beauty', Sparkles], ['salon', Scissors],
    ['sewing', Scissors], ['tailor', Shirt], ['cloth', Shirt], ['apparel', Shirt],
    ['stationery', Pencil], ['school', Pencil], ['pen', Pencil],
    ['electrical', Plug], ['electronic', Plug],
    ['gift', Gift], ['party', PartyPopper],
    ['hardware', Wrench], ['tool', Wrench], ['cutting', Wrench],
    ['health', HeartPulse], ['medical', HeartPulse], ['pharma', HeartPulse],
    ['hotel', Utensils], ['kitchen', Utensils], ['utensil', Utensils],
    ['restaurant', Utensils], ['food', Coffee], ['beverage', Coffee],
    ['industrial', Factory], ['consumable', Factory],
    ['kids', Baby], ['baby', Baby], ['toy', ToyBrick],
    ['office', Briefcase], ['clean', Droplet],
    ['home', HomeIcon], ['store', Store], ['shopping', ShoppingBag],
    ['bag', ShoppingBag], ['tag', Tag], ['grid', Grid], ['layers', Layers],
];

const getCategoryIcon = (category) => {
    if (!category) return Package;
    const haystack = `${category.icon || ''} ${category.name || ''} ${category.short_name || ''}`.toLowerCase();
    for (const [key, icon] of CATEGORY_ICON_RULES) {
        if (haystack.includes(key)) return icon;
    }
    return Package;
};

const getEntityId = (value) => {
    if (value && typeof value === 'object') return value.id;
    return value;
};

const getProductCategoryId = (product) => getEntityId(product.category ?? product.category_id);

/**
 * Every subcategory id a product is listed under: its home subcategory plus
 * any extra subcategory it opted into. Subcategory pages use this so a product
 * can appear in more than one listing.
 */
const getProductSubcategoryIds = (product) => {
    const ids = [];
    const push = (value) => {
        const id = getEntityId(value);
        if (id != null && !ids.some(existing => String(existing) === String(id))) ids.push(id);
    };
    push(product.subcategory ?? product.subcategory_id);
    (product.subcategory_ids || []).forEach(push);
    (product.extra_subcategories || []).forEach(sub => push(sub));
    return ids;
};

const getProductBrandNames = (product) => [
    product.brand_name,
    typeof product.brand === 'string' ? product.brand : null,
    product.brand_ref?.name,
].filter(Boolean).map(name => String(name).toLowerCase());

// A product is "unbranded" when it has no linked Brand record, or its brand
// string is the legacy placeholder "Generic".
const isUnbrandedProduct = (product) => {
    const hasLinkedBrand = Boolean(
        product.brand_ref ||
        product.brand_id ||
        (typeof product.brand === 'object' && product.brand?.id)
    );
    if (hasLinkedBrand) return false;

    const name = String(product.brand_name || product.brand || '').trim().toLowerCase();
    return !name || name === 'generic';
};

export default function Home() {
    const navigate = useNavigate();
    const [searchParams, setSearchParams] = useSearchParams();

    // A reload used to drop the user back to the homepage root: the selected
    // category, subcategory and brand live in React state and never touch the
    // URL. Seed them from the state saved on the last change so F5 lands where
    // the user was.
    const restoredBrowse = React.useMemo(
        () => loadBrowseState(typeof window !== 'undefined' ? window.sessionStorage : null),
        []
    );

    const [selectedCategory, setSelectedCategory] = useState(
        restoredBrowse?.categoryId ?? 'all'
    );
    const [searchQuery, setSearchQuery] = useState('');

    // Visual browsing state
    const [subcategories, setSubcategories] = useState([]);
    const [selectedSubcategory, setSelectedSubcategory] = useState(
        restoredBrowse?.subcategoryId ?? null
    );
    const [loadingSubcategories, setLoadingSubcategories] = useState(false);
    const [showSubcategoryView, setShowSubcategoryView] = useState(
        restoredBrowse?.showSubcategoryView ?? true
    );
    const [brands, setBrands] = useState([]);
    const [selectedBrand, setSelectedBrand] = useState(restoredBrowse?.brandId ?? null);
    const [loadingBrands, setLoadingBrands] = useState(false);
    const [showBrandRail, setShowBrandRail] = useState(false);
    const [brandRailOpen, setBrandRailOpen] = useState(false);
    const [showAllBrands, setShowAllBrands] = useState(false);
    const [filterOptions, setFilterOptions] = useState(null);
    const [businessTags, setBusinessTags] = useState([]);
    const [loadingBusinessTags, setLoadingBusinessTags] = useState(false);
    const [selectedBrands, setSelectedBrands] = useState(restoredBrowse?.brandNames ?? []);
    const [selectedFilterSubcategories, setSelectedFilterSubcategories] = useState(
        restoredBrowse?.filterSubcategoryIds ?? []
    );
    const [selectedTags, setSelectedTags] = useState(restoredBrowse?.tagIds ?? []);
    const [priceRange, setPriceRange] = useState({ min: '', max: '' });
    const [sortBy, setSortBy] = useState('default');
    const [loadingFilters, setLoadingFilters] = useState(false);
    const [mobileFiltersOpen, setMobileFiltersOpen] = useState(false);
    // Server-fetched matches when a global tag/business filter is active before
    // the full catalogue finishes loading, so clicking e.g. "Restaurants" shows
    // results in <300ms instead of waiting for all 1,361 products.
    const [serverFilteredProducts, setServerFilteredProducts] = useState(null);
    const [loadingServerFilter, setLoadingServerFilter] = useState(false);

    // Ref to track intentional navigation
    const intentionalNavRef = React.useRef({ subcategoryId: null, navigating: false });
    // True once, on the first effect run after a reload that restored state.
    const skipCategoryResetRef = React.useRef(
        Boolean(restoredBrowse && restoredBrowse.categoryId !== null)
    );

    const { products, categories, loading, loadingMore, allLoaded, error } = useProducts();
    const { cart, addToCart, removeFromCart, updateQuantity } = useCart();
    const activeFilterSubcategories = useMemo(() => (
        selectedSubcategory ? [selectedSubcategory] : selectedFilterSubcategories
    ), [selectedSubcategory, selectedFilterSubcategories]);

    // Persist the browse state so a reload lands on the same view. Written on
    // every change; the restored values above only seed the initial render.
    useEffect(() => {
        if (typeof window === 'undefined') return;
        saveBrowseState(window.sessionStorage, {
            categoryId: selectedCategory === 'all' ? null : selectedCategory,
            subcategoryId: selectedSubcategory,
            brandId: selectedBrand?.id ?? selectedBrand ?? null,
            brandParam: null,
            showSubcategoryView,
            filterSubcategoryIds: selectedFilterSubcategories,
            tagIds: selectedTags,
            brandNames: selectedBrands,
        });
    }, [
        selectedCategory,
        selectedSubcategory,
        selectedBrand,
        showSubcategoryView,
        selectedFilterSubcategories,
        selectedTags,
        selectedBrands,
    ]);

    // --- Browser back button / swipe support ---
    // Push a history entry when entering a deeper view
    useEffect(() => {
        const handlePopState = () => {
            // When back button is pressed, figure out what to close
            if (selectedBrand) {
                setSelectedBrand(null);
            } else if (showAllBrands) {
                setShowAllBrands(false);
            } else if (selectedSubcategory) {
                setSelectedSubcategory(null);
                setShowSubcategoryView(true);
            } else if (selectedCategory !== 'all') {
                setSelectedCategory('all');
            }
        };

        window.addEventListener('popstate', handlePopState);
        return () => window.removeEventListener('popstate', handlePopState);
    }, [selectedBrand, showAllBrands, selectedSubcategory, selectedCategory]);

    // The logo, search placeholder and Catalog tab ask for "take me home".
    // Reset every browse axis so the click leaves the subcategory instead of
    // reloading back into it.
    useEffect(() => {
        const handleReset = () => {
            setSelectedCategory('all');
            setSelectedSubcategory(null);
            setSelectedBrand(null);
            setSelectedBrands([]);
            setSelectedFilterSubcategories([]);
            setSelectedTags([]);
            setPriceRange({ min: '', max: '' });
            setSearchQuery('');
            setShowAllBrands(false);
            setShowSubcategoryView(true);
            setShowBrandRail(false);
            window.scrollTo({ top: 0, behavior: 'smooth' });
        };

        window.addEventListener(BROWSE_RESET_EVENT, handleReset);
        return () => window.removeEventListener(BROWSE_RESET_EVENT, handleReset);
    }, []);

    // Push history when navigating deeper
    const pushHistory = () => {
        window.history.pushState({ appNav: true }, '');
    };

    // Wrap state setters that represent "deeper" navigation
    const selectBrand = (brand) => {
        pushHistory();
        setSelectedBrand(brand);
    };
    const selectProduct = (product) => {
        if (product?.slug) {
            navigate(`/product/${product.slug}`);
        } else if (product?.id) {
            // Fallback for products without a slug
            navigate(`/product/${product.id}`);
        }
    };
    const selectSubcategory = (subcat) => {
        pushHistory();
        setSelectedSubcategory(subcat);
        // Tags are scoped per subcategory, so a tag picked in the previous
        // subcategory may not exist here. Clear it instead of leaving a filter
        // that silently matches nothing.
        setSelectedTags([]);
        setShowSubcategoryView(false);
    };
    const openAllBrands = () => {
        pushHistory();
        setShowAllBrands(true);
    };

    // Fetch subcategories when category changes
    useEffect(() => {
        // On the very first run after a reload we restored the browse state
        // from storage; do not wipe it — just refresh the subcategory list.
        if (skipCategoryResetRef.current) {
            skipCategoryResetRef.current = false;
            if (selectedCategory && selectedCategory !== 'all') {
                setLoadingSubcategories(true);
                productService.getSubcategoriesWithImages(selectedCategory)
                    .then(data => setSubcategories(data))
                    .catch(err => {
                        console.error('Failed to fetch subcategories:', err);
                        setSubcategories([]);
                    })
                    .finally(() => setLoadingSubcategories(false));
            }
            return;
        }

        if (intentionalNavRef.current.navigating) {
            const targetSubcat = intentionalNavRef.current.subcategoryId;
            intentionalNavRef.current = { subcategoryId: null, navigating: false };

            // Clear stale options so the previous category's tags/brands don't flash.
            setFilterOptions(null);

            const fetchSubcategoriesOnly = async () => {
                if (selectedCategory && selectedCategory !== 'all') {
                    setLoadingSubcategories(true);
                    try {
                        const data = await productService.getSubcategoriesWithImages(selectedCategory);
                        setSubcategories(data);
                    } catch (err) {
                        console.error('Failed to fetch subcategories:', err);
                        setSubcategories([]);
                    } finally {
                        setLoadingSubcategories(false);
                    }
                }
            };
            fetchSubcategoriesOnly();

            if (targetSubcat) {
                setSelectedSubcategory(targetSubcat);
                setShowSubcategoryView(false);
            }
            return;
        }

        setSelectedSubcategory(null);
        setSelectedBrands([]);
        setSelectedFilterSubcategories([]);
        setSelectedTags([]);
        setFilterOptions(null);
        setMobileFiltersOpen(false);
        const fetchSubcategories = async () => {
            if (selectedCategory && selectedCategory !== 'all') {
                setLoadingSubcategories(true);
                try {
                    const data = await productService.getSubcategoriesWithImages(selectedCategory);
                    setSubcategories(data);
                } catch (err) {
                    console.error('Failed to fetch subcategories:', err);
                    setSubcategories([]);
                } finally {
                    setLoadingSubcategories(false);
                }
            } else {
                setSubcategories([]);
            }
        };
        fetchSubcategories();
        setShowSubcategoryView(true);
    }, [selectedCategory]);

    // Fetch available brand and subcategory filters for the selected category
    useEffect(() => {
        let cancelled = false;

        // Unique key for the current filter scope (category + selected subcategories).
        // Used to detect when cached options belong to a different scope.
        const subcategoriesForFilterOptions = selectedSubcategory
            ? [selectedSubcategory]
            : selectedFilterSubcategories;
        const filterScopeKey = `${selectedCategory}|${subcategoriesForFilterOptions.join(',')}`;

        const fetchFilterOptions = async () => {
            if (!selectedCategory || selectedCategory === 'all') {
                setFilterOptions(null);
                return;
            }

            // Immediately drop options from a different scope so stale tags/brands
            // (e.g. the previous category) never flash before the new data arrives.
            setFilterOptions(prev => (prev && prev._scopeKey === filterScopeKey ? prev : null));

            setLoadingFilters(true);
            try {
                const data = await productService.getFilterOptions(
                    selectedCategory,
                    subcategoriesForFilterOptions
                );
                if (cancelled) return;
                setFilterOptions({ ...data, _scopeKey: filterScopeKey });
            } catch (err) {
                console.error('Failed to fetch filter options:', err);
                if (!cancelled) setFilterOptions(null);
            } finally {
                if (!cancelled) setLoadingFilters(false);
            }
        };

        fetchFilterOptions();

        return () => {
            cancelled = true;
        };
    }, [selectedCategory, selectedSubcategory, selectedFilterSubcategories]);

    // Fetch Business Tags for the homepage
    useEffect(() => {
        let cancelled = false;

        const fetchBusinessTags = async () => {
            setLoadingBusinessTags(true);
            try {
                const data = await productService.getTagGroupBySlug('business-type');
                if (!cancelled && data && data.tags) {
                    setBusinessTags(data.tags);
                }
            } catch (err) {
                console.error('Failed to fetch business tags:', err);
                // Graceful degradation: do not show the section
                if (!cancelled) setBusinessTags([]);
            } finally {
                if (!cancelled) setLoadingBusinessTags(false);
            }
        };

        fetchBusinessTags();

        // Refresh when the user returns to the tab (e.g. after admin edits)
        const handleVisibility = () => {
            if (document.visibilityState === 'visible') fetchBusinessTags();
        };
        document.addEventListener('visibilitychange', handleVisibility);
        return () => {
            cancelled = true;
            document.removeEventListener('visibilitychange', handleVisibility);
        };
    }, []);

    // Fetch server-filtered products immediately when a tag filter is active on
    // the homepage (e.g. "Shop by Business -> Restaurants"), or when a category
    // is opened before the full catalogue finishes downloading.
    useEffect(() => {
        const hasSpecificTags = selectedTags.length > 0 && !selectedTags.includes(UNTAGGED_TAG_ID);
        const shouldQueryServer = !allLoaded && (hasSpecificTags || selectedCategory !== 'all');

        if (!shouldQueryServer) {
            setServerFilteredProducts(null);
            setLoadingServerFilter(false);
            return;
        }

        let cancelled = false;
        setLoadingServerFilter(true);

        const fetchFiltered = async () => {
            try {
                const data = await productService.getProducts(
                    selectedCategory,
                    selectedBrands,
                    activeFilterSubcategories,
                    hasSpecificTags ? selectedTags : []
                );
                if (cancelled) return;
                const raw = Array.isArray(data) ? data : (data?.results || []);
                const normalized = raw.map(p => ({
                    ...p,
                    image: p.image_url || p.images?.[0]?.image || p.image,
                }));
                setServerFilteredProducts(normalized);
            } catch {
                if (!cancelled) setServerFilteredProducts(null);
            } finally {
                if (!cancelled) setLoadingServerFilter(false);
            }
        };

        fetchFiltered();
        return () => {
            cancelled = true;
        };
    }, [allLoaded, selectedCategory, selectedBrands, activeFilterSubcategories, selectedTags]);

    // Fetch brands right away so the brand rail loads with the rest of the page.
    useEffect(() => {
        let cancelled = false;

        const fetchBrands = async () => {
            setLoadingBrands(true);
            try {
                const data = await productService.getBrands();
                if (!cancelled) {
                    setBrands(data);
                    setShowBrandRail((data?.length || 0) > 0);
                }
            } catch (err) {
                console.error('Failed to fetch brands:', err);
                if (!cancelled) {
                    setBrands([]);
                    setShowBrandRail(false);
                }
            } finally {
                if (!cancelled) {
                    setLoadingBrands(false);
                }
            }
        };

        fetchBrands();

        return () => {
            cancelled = true;
        };
    }, []);

    // The brand list is fetched asynchronously, so a restored brand id has no
    // matching object on the first render. Resolve it once brands arrive, and
    // drop it if the brand no longer exists.
    useEffect(() => {
        if (!selectedBrand || typeof selectedBrand === 'object') return;
        if (brands.length === 0) return;
        const match = brands.find(b => String(b.id) === String(selectedBrand));
        setSelectedBrand(match || null);
    }, [brands, selectedBrand]);

    // Open a brand view when arriving with ?brand=<id|name> (e.g. from a product page)
    useEffect(() => {
        const brandParam = searchParams.get('brand');
        if (!brandParam || brands.length === 0) return;

        const match = brands.find(
            b => String(b.id) === String(brandParam) || b.name === brandParam
        );
        if (match) {
            setSelectedBrand(match);
            setShowSubcategoryView(false);
            // Clean the query param so a refresh doesn't re-trigger it
            setSearchParams({}, { replace: true });
        }
    }, [brands, searchParams, setSearchParams]);

    const handleBackToSubcategories = () => {
        setSelectedSubcategory(null);
        setSelectedFilterSubcategories([]);
        setSelectedTags([]);
        setShowSubcategoryView(true);
    };

    const handleBrandFilterChange = (brands) => {
        setSelectedBrands(brands);
        setShowSubcategoryView(false);
    };

    const handleSubcategoryFilterChange = (subcategories) => {
        setSelectedSubcategory(null);
        setSelectedFilterSubcategories(subcategories);
        // Same reason as selectSubcategory: the available tags change with the
        // subcategory scope, so a stale tag would filter nothing.
        setSelectedTags([]);
        setShowSubcategoryView(false);
    };

    const handleTagFilterChange = (tags) => {
        setSelectedTags(tags);
        setShowSubcategoryView(false);
    };

    const clearAllFilters = () => {
        setSelectedBrands([]);
        setSelectedSubcategory(null);
        setSelectedFilterSubcategories([]);
        setSelectedTags([]);
        setPriceRange({ min: '', max: '' });
        setShowSubcategoryView(false);
    };

    const navigateToCategory = (categoryId, subcategoryId) => {
        setSearchQuery('');
        setSelectedBrands([]);
        setSelectedFilterSubcategories([]);
        setSelectedTags([]);
        // Drop the previous category's filter options right away so its tags/brands
        // never flash while the new category's options are being fetched.
        setFilterOptions(null);
        if (subcategoryId) {
            intentionalNavRef.current = { subcategoryId: subcategoryId, navigating: true };
        }
        setSelectedCategory(categoryId);
        if (!subcategoryId) {
            setSelectedSubcategory(null);
            setShowSubcategoryView(true);
        }
        window.scrollTo({ top: 0, behavior: 'smooth' });
    };

    const filteredProducts = useMemo(() => {
        return products.filter(product => {
            const query = searchQuery.toLowerCase().trim();
            const productBrandNames = getProductBrandNames(product);
            const matchesSearch = !query || (
                (product.name || '').toLowerCase().includes(query) ||
                (product.sku || '').toLowerCase().includes(query) ||
                productBrandNames.some(brand => brand.includes(query)) ||
                (product.description || '').toLowerCase().includes(query) ||
                (product.category_name || '').toLowerCase().includes(query) ||
                (product.subcategory_name || '').toLowerCase().includes(query) ||
                (product.key_features || '').toLowerCase().includes(query)
            );
            const matchesCategory = selectedCategory === 'all' || String(getProductCategoryId(product)) === String(selectedCategory);
            const matchesSubcategory = activeFilterSubcategories.length === 0 ||
                activeFilterSubcategories.some(subcategoryId =>
                    getProductSubcategoryIds(product).some(id => String(id) === String(subcategoryId)));
            const brandFilterNames = selectedBrands.filter(b => b !== 'Unbranded');
            const wantsUnbranded = selectedBrands.includes('Unbranded');
            const matchesBrand = selectedBrands.length === 0 || (
                // Match a named brand, unless the only selection is "Unbranded"
                (brandFilterNames.length > 0 &&
                    brandFilterNames.some(brand => productBrandNames.includes(String(brand).toLowerCase()))) ||
                (wantsUnbranded && isUnbrandedProduct(product))
            );

            // Tag logic: OR within group, AND across groups
            let matchesTags = true;
            if (selectedTags.length > 0) {
                const productTagIds = (product.tag_list || []).map(t => t.id);

                // "Others" is a pseudo-tag: it matches products with no tags at all.
                if (selectedTags.includes(UNTAGGED_TAG_ID)) {
                    matchesTags = productTagIds.length === 0;
                } else if (filterOptions?.tag_groups) {
                    // 1. Group selected tags by their TagGroup
                    const selectedGroups = {};
                    const unscopedTagIds = [];
                    for (const tagId of selectedTags) {
                        // Find which group this tag belongs to
                        const group = filterOptions.tag_groups.find(g => g.tags.some(t => t.id === tagId));
                        if (group) {
                            if (!selectedGroups[group.id]) selectedGroups[group.id] = [];
                            selectedGroups[group.id].push(tagId);
                        } else {
                            // Tag is not offered in the current scope. Filter by it
                            // anyway so results match the active-filter badge instead
                            // of silently ignoring the selection.
                            unscopedTagIds.push(tagId);
                        }
                    }

                    // 2. Check each group
                    for (const groupId in selectedGroups) {
                        const groupSelectedTagIds = selectedGroups[groupId];
                        // Product must have AT LEAST ONE tag from this group (OR logic within group)
                        const hasTagFromGroup = groupSelectedTagIds.some(tagId => productTagIds.includes(tagId));
                        if (!hasTagFromGroup) {
                            matchesTags = false;
                            break; // Failed AND condition across groups
                        }
                    }

                    if (matchesTags && unscopedTagIds.length > 0) {
                        matchesTags = unscopedTagIds.some(tagId => productTagIds.includes(tagId));
                    }
                } else if (selectedCategory === 'all') {
                    // Global fallback: when no category is selected, just check if product has ALL selected tags
                    matchesTags = selectedTags.every(tagId => productTagIds.includes(tagId));
                }
                // Otherwise the category's tag groups are still loading. Leave the
                // filter inactive rather than briefly applying the wrong AND logic.
            }

            const matchesPrice = (() => {
                const min = parseFloat(priceRange?.min);
                const max = parseFloat(priceRange?.max);
                // Price-on-request products have no price to compare, so a price
                // filter must not silently drop them.
                if (product.price_on_request) return true;
                const price = parseFloat(product.base_price);
                if (isNaN(price)) return true;
                if (!isNaN(min) && price < min) return false;
                if (!isNaN(max) && price > max) return false;
                return true;
            })();

            return matchesSearch && matchesCategory && matchesSubcategory && matchesBrand && matchesTags && matchesPrice;
        });
    }, [products, searchQuery, selectedCategory, activeFilterSubcategories, selectedBrands, selectedTags, filterOptions, priceRange]);

    // While the full catalogue is still streaming in, prefer instant server-filtered
    // results whenever client-side filtering would otherwise operate on a partial list.
    const displayedProducts = useMemo(() => {
        let list;
        if (!allLoaded && serverFilteredProducts !== null && serverFilteredProducts.length >= filteredProducts.length) {
            list = serverFilteredProducts;
        } else {
            list = filteredProducts;
        }

        if (sortBy === 'default') return list;

        const sorted = [...list];
        // Price-on-request products have no price; keep them at the end of a
        // price sort instead of letting NaN scramble the order.
        const priceOf = (p) => {
            const value = parseFloat(p.base_price);
            return isNaN(value) ? Number.POSITIVE_INFINITY : value;
        };
        switch (sortBy) {
            case 'price-asc':
                sorted.sort((a, b) => priceOf(a) - priceOf(b));
                break;
            case 'price-desc':
                sorted.sort((a, b) => {
                    const av = priceOf(a);
                    const bv = priceOf(b);
                    if (av === bv) return 0;
                    return av === Number.POSITIVE_INFINITY ? 1 : bv === Number.POSITIVE_INFINITY ? -1 : bv - av;
                });
                break;
            case 'name-asc':
                sorted.sort((a, b) => (a.name || '').localeCompare(b.name || ''));
                break;
            case 'newest':
                sorted.sort((a, b) => new Date(b.created_at || 0) - new Date(a.created_at || 0));
                break;
            default:
                break;
        }
        return sorted;
    }, [allLoaded, serverFilteredProducts, filteredProducts, sortBy]);

    // Products in the current subcategory scope that carry no tags. Drives the
    // "Others" tile in the tag rail.
    const untaggedCount = useMemo(() => {
        if (activeFilterSubcategories.length === 0) return 0;

        return products.filter(product => {
            const matchesCategory = selectedCategory === 'all' ||
                String(getProductCategoryId(product)) === String(selectedCategory);
            const matchesSubcategory = activeFilterSubcategories.some(
                subcategoryId => getProductSubcategoryIds(product).some(id => String(id) === String(subcategoryId))
            );
            return matchesCategory && matchesSubcategory && (product.tag_list || []).length === 0;
        }).length;
    }, [products, selectedCategory, activeFilterSubcategories]);

    const productsByCategory = useMemo(() => {
        const groups = new Map();

        products.forEach((product) => {
            const categoryId = String(getProductCategoryId(product) || '');
            if (!categoryId) return;

            if (!groups.has(categoryId)) {
                groups.set(categoryId, []);
            }
            groups.get(categoryId).push(product);
        });

        return groups;
    }, [products]);

    const brandKeysByCategory = useMemo(() => {
        const groups = new Map();

        products.forEach((product) => {
            const categoryId = String(getProductCategoryId(product) || '');
            if (!categoryId) return;

            if (!groups.has(categoryId)) {
                groups.set(categoryId, new Set());
            }

            const keys = groups.get(categoryId);
            if (product.brand_id) keys.add(`id:${product.brand_id}`);
            if (typeof product.brand === 'object' && product.brand?.id) keys.add(`id:${product.brand.id}`);
            if (typeof product.brand === 'number') keys.add(`id:${product.brand}`);
            getProductBrandNames(product).forEach(name => keys.add(`name:${name}`));
        });

        return groups;
    }, [products]);

    const visibleBrands = useMemo(() => {
        const isGeneric = (name) => String(name || '').trim().toLowerCase() === 'generic';

        if (selectedCategory === 'all') {
            return brands.filter(b => !isGeneric(b.name));
        }

        // Prefer the authoritative brand list from filter options. It is computed
        // by the backend across the whole category, whereas `brandKeysByCategory`
        // is derived from the paginated product list and can miss brands whose
        // products are not on the first page.
        if (filterOptions?.brands?.length) {
            const brandsByName = new Map(brands.map(b => [b.name.toLowerCase(), b]));
            return filterOptions.brands
                .filter(fb => !fb.is_unbranded && !isGeneric(fb.name))
                .map(fb => {
                    const match = brandsByName.get(fb.name.toLowerCase());
                    // Fall back to a synthetic entry when the filter reports a brand
                    // that has no linked Brand record (e.g. a legacy brand string).
                    return match || { id: `name:${fb.name}`, name: fb.name, logo_url: null, logo: null };
                });
        }

        // Fallback: derive from the loaded products (may be incomplete).
        const currentCategoryBrandKeys = brandKeysByCategory.get(String(selectedCategory));
        if (!currentCategoryBrandKeys) return [];

        return brands.filter(brand =>
            !isGeneric(brand.name) && (
                currentCategoryBrandKeys.has(`id:${brand.id}`) ||
                currentCategoryBrandKeys.has(`name:${brand.name.toLowerCase()}`)
            )
        );
    }, [brands, selectedCategory, brandKeysByCategory, filterOptions]);

    const currentCategoryName = categories.find(c => c.id === selectedCategory)?.name || 'All Products';
    const activeSubcategory = subcategories.find(s => s.id === selectedSubcategory);

    if (loading) {
        return (
            <>
                {/* Desktop Search Portal Skeleton */}
                {document.getElementById('desktop-search-container') && createPortal(
                    <div className="flex items-center bg-gray-100 rounded-lg px-3 py-2 w-full animate-pulse">
                        <div className="w-5 h-5 bg-gray-200 rounded-full flex-shrink-0"></div>
                        <div className="flex-1 ml-2 h-5 bg-gray-200 rounded w-32"></div>
                    </div>,
                    document.getElementById('desktop-search-container')
                )}

                {/* Mobile Search + Category Tabs Skeleton */}
                {document.getElementById('header-extension') && createPortal(
                    <div className="px-3 sm:px-4 pb-2 pt-1 bg-white sm:hidden animate-pulse">
                        <div className="h-10 bg-gray-100 rounded-lg mb-2"></div>
                        <div className="flex gap-2 overflow-hidden pb-1">
                            {[1, 2, 3, 4, 5].map(i => (
                                <div key={i} className="h-9 w-24 bg-gray-100 rounded-lg flex-shrink-0"></div>
                            ))}
                        </div>
                    </div>,
                    document.getElementById('header-extension')
                )}

                <div className="animate-pulse mt-2 sm:mt-4">
                    {/* Skeleton Brand Row */}
                    <div className="mb-6">
                        <div className="h-5 w-32 bg-gray-200 rounded mb-3"></div>
                        <div className="flex gap-3 overflow-hidden">
                            {[1, 2, 3, 4, 5, 6].map(i => (
                                <div key={i} className="w-20 h-20 sm:w-24 sm:h-24 bg-gray-200 rounded-xl flex-shrink-0"></div>
                            ))}
                        </div>
                    </div>

                    {/* Skeleton Product Cards */}
                    <div className="h-5 w-28 bg-gray-200 rounded mb-3"></div>
                    <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-3 sm:gap-4">
                        {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map(i => (
                            <div key={i} className="bg-white rounded-xl p-3 shadow-sm border border-gray-100">
                                <div className="h-32 sm:h-40 bg-gray-200 rounded-lg mb-3"></div>
                                <div className="h-4 bg-gray-200 rounded w-3/4 mb-2"></div>
                                <div className="h-3 bg-gray-200 rounded w-1/2 mb-3"></div>
                                <div className="h-6 bg-gray-200 rounded w-1/3"></div>
                            </div>
                        ))}
                    </div>

                    {/* Loading message */}
                    <div className="text-center mt-6">
                        <div className="inline-flex items-center gap-2 text-gray-500 text-sm">
                            <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-emerald-600"></div>
                            Loading Anantamart...
                        </div>
                    </div>
                </div>
            </>
        );
    }

    if (error) {
        return (
            <div className="min-h-[60vh] flex items-center justify-center px-4">
                <div className="bg-red-50 border-2 border-red-200 rounded-lg sm:rounded-xl p-6 sm:p-8 max-w-md w-full">
                    <h2 className="text-lg sm:text-xl font-bold text-red-600 mb-2">Connection Error</h2>
                    <p className="text-sm sm:text-base text-red-700 mb-4">{error}</p>
                    <button onClick={() => window.location.reload()} className="mt-4 px-4 py-2 bg-red-600 text-white rounded hover:bg-red-700 w-full">
                        Retry Connection
                    </button>
                </div>
            </div>
        );
    }

    // If a brand is selected, show the brand page
    if (selectedBrand) {
        return (
            <>
                <Suspense fallback={<ViewFallback />}>
                    <BrandPage
                        brand={selectedBrand}
                        allProducts={products}
                        onBack={() => setSelectedBrand(null)}
                        onProductClick={(product) => selectProduct(product)}
                        onAddToCart={addToCart}
                        updateQuantity={updateQuantity}
                    />
                </Suspense>
            </>
        );
    }

    // If showing all brands view
    if (showAllBrands) {
        return (
            <Suspense fallback={<ViewFallback />}>
                <AllBrands
                    brands={brands}
                    onBrandClick={(brand) => { selectBrand(brand); setShowAllBrands(false); }}
                    onBack={() => setShowAllBrands(false)}
                />
            </Suspense>
        );
    }

    const isProductView = selectedCategory !== 'all' && !showSubcategoryView && !searchQuery;

    return (
        <>
            {/* Desktop Search Portal (rendered into Layout header) */}
            {document.getElementById('desktop-search-container') && createPortal(
                <div className="flex items-center bg-gray-100 rounded-lg px-3 py-2 w-full">
                    <Search className="w-5 h-5 text-gray-400 flex-shrink-0" />
                    <input
                        type="text"
                        placeholder="Search products..."
                        value={searchQuery}
                        onChange={(e) => setSearchQuery(e.target.value)}
                        className="flex-1 ml-2 bg-transparent outline-none text-base min-w-0"
                        autoFocus={false}
                    />
                </div>,
                document.getElementById('desktop-search-container')
            )}

            {/* Mobile search input, portalled into the header row between the
                logo and the cart so it shares that row instead of taking its own. */}
            {document.getElementById('mobile-search-slot') && createPortal(
                <div className="flex items-center bg-gray-100 rounded-lg px-2.5 py-1.5">
                    <Search className="w-4 h-4 text-gray-400 flex-shrink-0" />
                    <input
                        type="text"
                        placeholder="Search..."
                        value={searchQuery}
                        onChange={(e) => setSearchQuery(e.target.value)}
                        className="flex-1 ml-2 bg-transparent outline-none text-base min-w-0"
                    />
                </div>,
                document.getElementById('mobile-search-slot')
            )}

            {/* Mobile Category Tabs - rendered inside header via portal */}
            {document.getElementById('header-extension') && createPortal(
                <div className="px-3 sm:px-4 pb-1 pt-0.5 bg-white sm:hidden">
                    {/* Category/Subcategory Tabs */}
                    <div className="flex gap-2 overflow-x-auto pb-0.5 scrollbar-hide">
                        {isProductView && subcategories && subcategories.length > 0 ? (
                            <>
                                <button
                                    onClick={() => handleSubcategoryFilterChange([])}
                                    className={`flex items-center gap-1.5 sm:gap-2 px-3 sm:px-4 py-2 rounded-lg font-medium text-xs sm:text-sm whitespace-nowrap transition-all touch-manipulation ${activeFilterSubcategories.length === 0
                                        ? 'bg-emerald-600 text-white shadow-md'
                                        : 'bg-gray-200 text-gray-700 active:bg-gray-300'
                                        }`}
                                >
                                    <span>All</span>
                                </button>
                                {subcategories.map((subcat) => {
                                    const isActive = activeFilterSubcategories.includes(subcat.id) || activeFilterSubcategories.includes(String(subcat.id));
                                    return (
                                        <button
                                            key={subcat.id}
                                            onClick={() => handleSubcategoryFilterChange([subcat.id])}
                                            className={`flex items-center gap-1.5 sm:gap-2 px-3 sm:px-4 py-2 rounded-lg font-medium text-xs sm:text-sm whitespace-nowrap transition-all touch-manipulation ${isActive
                                                ? 'bg-emerald-600 text-white shadow-md'
                                                : 'bg-gray-200 text-gray-700 active:bg-gray-300'
                                                }`}
                                        >
                                            {subcat.image && (
                                                <img src={getOptimizedImageUrl(subcat.image, { width: 40 })} className="w-4 h-4 sm:w-5 sm:h-5 rounded-full object-cover flex-shrink-0 bg-white" alt="" />
                                            )}
                                            <span>{subcat.name}</span>
                                        </button>
                                    );
                                })}
                            </>
                        ) : (
                            <>
                                <button
                                    onClick={() => {
                                        setSelectedCategory('all');
                                        setSelectedBrand(null);
                                        setSelectedSubcategory(null);
                                        setShowSubcategoryView(true);
                                    }}
                                    className={`flex flex-col items-center gap-0.5 px-2 py-1.5 rounded-lg font-medium text-[10px] leading-tight whitespace-nowrap transition-all touch-manipulation ${selectedCategory === 'all'
                                        ? 'bg-emerald-600 text-white shadow-md'
                                        : 'bg-gray-200 text-gray-700 active:bg-gray-300'
                                        }`}
                                >
                                    <Package className={`w-5 h-5 flex-shrink-0 ${selectedCategory === 'all' ? 'text-white' : 'text-emerald-600'}`} />
                                    <span>Home</span>
                                </button>

                                {categories && categories.map((category) => {
                                    const CategoryIcon = getCategoryIcon(category);
                                    const isActive = selectedCategory === category.id;
                                    return (
                                        <button
                                            key={category.id}
                                            onClick={() => {
                                                setSelectedCategory(category.id);
                                                setSelectedBrand(null);
                                                setSelectedSubcategory(null);
                                                setShowSubcategoryView(true);
                                            }}
                                            className={`flex flex-col items-center gap-0.5 px-2 py-1.5 rounded-lg font-medium text-[10px] leading-tight whitespace-nowrap transition-all touch-manipulation ${isActive
                                                ? 'bg-emerald-600 text-white shadow-md'
                                                : 'bg-gray-200 text-gray-700 active:bg-gray-300'
                                                }`}
                                        >
                                            <CategoryIcon className={`w-5 h-5 flex-shrink-0 ${isActive ? 'text-white' : 'text-emerald-600'}`} />
                                            <span className="max-w-[64px] truncate">{category.short_name || category.name}</span>
                                        </button>
                                    );
                                })}
                            </>
                        )}
                    </div>
                </div>,
                document.getElementById('header-extension')
            )}

            {/* Brand Horizontal Scroll — shown on the category landing view only.
                Inside a subcategory it stacked a sixth band above the products
                (pills, rail, eyebrow, heading, back link, filter row) and pushed
                the grid below the fold. Brands stay reachable from the Brand
                filter in the filter tab. */}
            {!selectedSubcategory && showBrandRail && visibleBrands.length > 0 && (
                <div className="mb-5">
                    <div className="flex items-center justify-between mb-3 px-1">
                        <h3 className="text-base sm:text-lg font-bold text-gray-800">
                            Browse by Brand
                        </h3>
                        <div className="flex items-center gap-3">
                            <button
                                type="button"
                                onClick={() => setBrandRailOpen(open => !open)}
                                aria-expanded={brandRailOpen}
                                className="flex items-center gap-1 text-xs sm:text-sm font-medium text-emerald-600 hover:text-emerald-700 py-0.5"
                            >
                                {brandRailOpen ? 'Less' : 'More'}
                                {brandRailOpen
                                    ? <ChevronUp className="w-4 h-4" aria-hidden="true" />
                                    : <ChevronDown className="w-4 h-4" aria-hidden="true" />}
                            </button>
                            <button
                                onClick={() => openAllBrands()}
                                className="text-xs sm:text-sm font-medium text-emerald-600 hover:text-emerald-700 transition-colors flex items-center gap-1"
                            >
                                View All <span className="text-lg">›</span>
                            </button>
                        </div>
                    </div>
                    {brandRailOpen && (
                        <BrandGrid
                            brands={visibleBrands}
                            onBrandClick={(brand) => selectBrand(brand)}
                            isLoading={loadingBrands}
                        />
                    )}
                </div>
            )}

            {/* Page Title */}
            <div className="mb-1.5 sm:mb-4 px-1 flex items-start justify-between gap-3">
                <div className="min-w-0">
                    {searchQuery ? (
                        <h2 className="text-base sm:text-lg font-bold text-gray-800">
                            Search Results for "{searchQuery}"
                            <span className="text-xs font-normal text-gray-500 bg-gray-100 px-2 py-1 rounded-full border border-gray-200">
                                {displayedProducts.length} items
                            </span>
                        </h2>
                    ) : selectedSubcategory && activeSubcategory ? (
                        /* Breadcrumb replaces the old eyebrow + heading + back
                           button, which together took three lines above the
                           grid. The category crumb is the way back. */
                        <nav aria-label="Breadcrumb" className="flex items-center gap-1 text-sm min-w-0">
                            <button
                                onClick={handleBackToSubcategories}
                                className="font-medium text-emerald-600 hover:text-emerald-700 hover:underline truncate max-w-[45%]"
                            >
                                {currentCategoryName}
                            </button>
                            <ChevronRight className="w-4 h-4 text-gray-400 flex-shrink-0" aria-hidden="true" />
                            <span className="font-bold text-gray-900 truncate" aria-current="page">
                                {activeSubcategory.name}
                            </span>
                            <span className="ml-1 flex-shrink-0 text-[11px] font-normal text-gray-500 bg-gray-100 px-1.5 py-0.5 rounded-full border border-gray-200">
                                {displayedProducts.length}
                            </span>
                        </nav>
                    ) : (
                        <h2 className="text-base sm:text-lg font-bold text-gray-800">
                            {selectedCategory === 'all' ? 'All Products' : currentCategoryName}
                        </h2>
                    )}
                </div>

                {selectedCategory !== 'all' && !isProductView && (
                    <button
                        onClick={() => setMobileFiltersOpen(true)}
                        className="lg:hidden inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-2 text-xs font-semibold text-white shadow-sm active:bg-emerald-700"
                    >
                        <FilterIcon className="w-4 h-4" />
                        <span>Filters</span>
                        {(selectedBrands.length + activeFilterSubcategories.length + selectedTags.length) > 0 && (
                            <span className="bg-white text-emerald-700 rounded-full px-1.5 py-0.5 text-[10px] leading-none">
                                {selectedBrands.length + activeFilterSubcategories.length + selectedTags.length}
                            </span>
                        )}
                    </button>
                )}
            </div>

            <div className="lg:hidden">
                <FilterSidebar
                    categoryId={selectedCategory}
                    filterOptions={filterOptions}
                    selectedBrands={selectedBrands}
                    selectedSubcategories={activeFilterSubcategories}
                    selectedTags={selectedTags}
                    priceRange={priceRange}
                    onPriceChange={setPriceRange}
                    onBrandChange={handleBrandFilterChange}
                    onSubcategoryChange={handleSubcategoryFilterChange}
                    onTagChange={handleTagFilterChange}
                    onClearAll={clearAllFilters}
                    isLoading={loadingFilters}
                    isMobile
                    isOpen={mobileFiltersOpen}
                    onToggle={() => setMobileFiltersOpen(open => !open)}
                    hideFab={isProductView}
                />
            </div>

            {/* Subcategory Grid */}
            {selectedCategory !== 'all' && showSubcategoryView && subcategories.length > 0 && !searchQuery && (
                <div className="mb-6">
                    <div className="flex gap-4 items-start">
                        <div className="hidden lg:block">
                            <FilterSidebar
                                categoryId={selectedCategory}
                                filterOptions={filterOptions}
                                selectedBrands={selectedBrands}
                                selectedSubcategories={activeFilterSubcategories}
                                selectedTags={selectedTags}
                                priceRange={priceRange}
                                onPriceChange={setPriceRange}
                                onBrandChange={handleBrandFilterChange}
                                onSubcategoryChange={handleSubcategoryFilterChange}
                                onTagChange={handleTagFilterChange}
                                onClearAll={clearAllFilters}
                                isLoading={loadingFilters}
                            />
                        </div>

                        <div className="flex-1 min-w-0">
                            <div className="flex items-center justify-between mb-3 px-1">
                                <h3 className="text-sm sm:text-base font-bold text-gray-700">Browse by Subcategory</h3>
                                <button
                                    onClick={() => setShowSubcategoryView(false)}
                                    className="text-xs text-emerald-600 hover:text-emerald-700 font-medium"
                                >
                                    View All Products
                                </button>
                            </div>
                            <SubcategoryGrid
                                subcategories={subcategories}
                                onSubcategoryClick={(subcat) => {
                                    selectSubcategory(subcat.id);
                                }}
                                isLoading={loadingSubcategories}
                            />
                        </div>
                    </div>
                </div>
            )}

            {/* MAIN PRODUCT DISPLAY */}
            {(!showSubcategoryView || selectedCategory === 'all' || searchQuery || selectedTags.length > 0) && (
                <>
                    {/* SCENARIO A: HOMEPAGE */}
                    {selectedCategory === 'all' && !searchQuery && selectedTags.length === 0 ? (
                        <div className="space-y-8 pb-10">
                            
                            {/* Shop by Business Section */}
                            {!loadingBusinessTags && businessTags && businessTags.length > 0 && (
                                <div className="pb-4 border-b border-gray-100">
                                    <div className="flex items-center justify-between mb-4 px-1">
                                        <h2 className="text-base sm:text-lg font-bold text-gray-800">
                                            Shop by Business
                                        </h2>
                                    </div>
                                    {/* 9 tiles per row on desktop, matching Shop by Category. */}
                                    <div className="grid grid-cols-4 sm:grid-cols-5 md:grid-cols-6 lg:grid-cols-9 gap-2.5 sm:gap-3 lg:gap-3 xl:gap-4">
                                        {businessTags.map((tag, index) => (
                                            <div
                                                key={tag.id}
                                                onClick={() => {
                                                    // When a business is clicked, we filter globally by this tag
                                                    setSelectedTags([tag.id]);
                                                    window.scrollTo({ top: 0, behavior: 'smooth' });
                                                }}
                                                className="group flex flex-col items-center cursor-pointer min-w-0"
                                            >
                                                {/* SQUARE CONTAINER */}
                                                <div className={`w-full aspect-square bg-white border border-gray-200 rounded-xl flex items-center justify-center shadow-sm transition-all duration-200 group-hover:shadow-md group-hover:border-emerald-500 group-hover:-translate-y-1 overflow-hidden ${tag.image ? '' : 'p-2 sm:p-3'}`}>
                                                    {tag.image ? (
                                                        <img
                                                            src={tag.image_url || tag.image}
                                                            alt={tag.name}
                                                            width="96"
                                                            height="96"
                                                            className="w-full h-full object-cover"
                                                            loading={index < 8 ? "eager" : "lazy"}
                                                            fetchpriority={index < 4 ? "high" : "auto"}
                                                            decoding={index < 8 ? "sync" : "async"}
                                                        />
                                                    ) : (
                                                        <Tag className="w-7 h-7 sm:w-8 sm:h-8 text-emerald-600 group-hover:scale-110 transition-transform duration-200" />
                                                    )}
                                                </div>
                                                {/* TEXT LABEL */}
                                                <div className="mt-1.5 sm:mt-2 w-full px-0.5 text-center">
                                                    <span className="text-[11px] sm:text-xs font-semibold text-gray-800 line-clamp-2 leading-tight group-hover:text-emerald-700 transition-colors">
                                                        {tag.name}
                                                    </span>
                                                </div>
                                            </div>
                                        ))}
                                    </div>
                                </div>
                            )}

                            <CategoryDirectory
                                categories={categories}
                                onSelectCategory={(id) => {
                                    setSelectedCategory(id);
                                    window.scrollTo({ top: 0, behavior: 'smooth' });
                                }}
                            />

                            <div className="space-y-6 border-t border-gray-100 pt-6">
                                {categories.map((category, catIndex) => {
                                    const CategoryIcon = getCategoryIcon(category.name);
                                    const categoryProducts = productsByCategory.get(String(category.id)) || [];

                                    if (categoryProducts.length === 0 && !loadingMore) return null;

                                    return (
                                        <div key={category.id} className="border-b border-gray-100 pb-4 last:border-0">
                                            <div className="flex items-center justify-between mb-3 px-1">
                                                <h3 className="text-lg sm:text-xl font-bold text-gray-800 flex items-center gap-2">
                                                    {CategoryIcon && <CategoryIcon className="w-5 h-5 text-emerald-600" />}
                                                    {category.name}
                                                </h3>
                                                <button
                                                    onClick={() => {
                                                        setSelectedCategory(category.id);
                                                        window.scrollTo({ top: 0, behavior: 'smooth' });
                                                    }}
                                                    className="text-xs sm:text-sm font-medium text-emerald-600 hover:text-emerald-700 bg-emerald-50 px-3 py-1 rounded-full transition-colors"
                                                >
                                                    View All
                                                </button>
                                            </div>
                                            <div className="flex overflow-x-auto gap-3 sm:gap-4 pb-1 -mx-3 px-3 scrollbar-hide snap-x">
                                                {categoryProducts.length === 0 && loadingMore && [1, 2, 3, 4].map((item) => (
                                                    <div key={item} className="flex-shrink-0 w-[160px] sm:w-[200px] snap-start">
                                                        <div className="h-[318px] sm:h-[376px] rounded-lg sm:rounded-xl bg-white shadow-sm overflow-hidden animate-pulse">
                                                            <div className="h-[160px] sm:h-[200px] bg-gray-100"></div>
                                                            <div className="p-3 space-y-2">
                                                                <div className="h-6 w-20 rounded bg-gray-100"></div>
                                                                <div className="h-4 w-full rounded bg-gray-100"></div>
                                                                <div className="h-4 w-3/4 rounded bg-gray-100"></div>
                                                                <div className="h-3 w-24 rounded bg-gray-100"></div>
                                                            </div>
                                                        </div>
                                                    </div>
                                                ))}
                                                {categoryProducts.slice(0, 8).map((product, index) => (
                                                    <div key={product.id} className="flex-shrink-0 w-[160px] sm:w-[200px] snap-start">
                                                        <ProductCard
                                                            product={product}
                                                            cart={cart}
                                                            removeFromCart={removeFromCart}
                                                            updateQuantity={updateQuantity}
                                                            onAddToCart={addToCart}
                                                            onViewDetails={() => selectProduct(product)}
                                                            onNavigateToCategory={navigateToCategory}
                                                            priority={catIndex === 0 && index < 3}
                                                        />
                                                    </div>
                                                ))}
                                                {categoryProducts.length > 8 && (
                                                    <div className="flex-shrink-0 w-[100px] sm:w-[120px] flex items-center justify-center snap-start">
                                                        <button
                                                            onClick={() => {
                                                                setSelectedCategory(category.id);
                                                                window.scrollTo({ top: 0, behavior: 'smooth' });
                                                            }}
                                                            className="flex flex-col items-center gap-2 text-gray-500 hover:text-emerald-600"
                                                        >
                                                            <div className="w-10 h-10 sm:w-12 sm:h-12 rounded-full bg-gray-100 flex items-center justify-center">
                                                                <span className="text-xl font-bold">→</span>
                                                            </div>
                                                            <span className="text-xs font-bold">See All</span>
                                                        </button>
                                                    </div>
                                                )}
                                            </div>
                                        </div>
                                    );
                                })}
                            </div>
                        </div>
                    ) : (
                        /* SCENARIO B: STANDARD GRID */
                        <div className={isProductView ? "flex h-[calc(100vh-130px)] sm:h-auto -mx-3 sm:mx-0 sm:block" : ""}>
                            {/* Mobile Left Sidebar (Only visible in product view) */}
                            {isProductView && (
                                <div className="w-[76px] flex-shrink-0 bg-white overflow-y-auto scrollbar-hide sm:hidden h-full border-r border-gray-100">
                                    {loadingFilters ? (
                                        <TagDirectorySkeleton />
                                    ) : (
                                        <TagDirectory 
                                            tags={filterOptions?.tag_groups?.flatMap(group => group.tags) || []}
                                            selectedTags={selectedTags}
                                            untaggedCount={untaggedCount}
                                            onSelectTag={(tag) => {
                                                const isSelected = selectedTags.includes(tag.id) || selectedTags.includes(String(tag.id));
                                                setSelectedTags(isSelected ? [] : [tag.id]);
                                            }}
                                        />
                                    )}
                                </div>
                            )}

                            {/* Main Content / Product Grid */}
                            <div className={isProductView ? "flex-1 overflow-y-auto h-full sm:h-auto sm:overflow-visible bg-white relative" : ""}>
                                {/* Sticky Filter Header for Mobile */}
                                {isProductView && (
                                    <div className="sticky top-0 bg-white z-20 px-2 py-1.5 border-b border-gray-100 sm:hidden flex items-center gap-2 overflow-x-auto scrollbar-hide">
                                        <button 
                                            onClick={() => setMobileFiltersOpen(true)}
                                            className="flex items-center gap-1 border border-gray-300 rounded-lg px-2.5 py-1.5 text-xs font-medium text-gray-700 whitespace-nowrap bg-white shadow-sm"
                                        >
                                            <FilterIcon className="w-3.5 h-3.5" />
                                            Filters
                                            {(selectedBrands.length + activeFilterSubcategories.length + selectedTags.length) > 0 && (
                                                <span className="ml-1 bg-green-600 text-white rounded-full px-1.5 py-0.5 text-[9px] leading-none">
                                                    {selectedBrands.length + activeFilterSubcategories.length + selectedTags.length}
                                                </span>
                                            )}
                                        </button>
                                        <select
                                            value={sortBy}
                                            onChange={(e) => setSortBy(e.target.value)}
                                            aria-label="Sort products"
                                            className="border border-gray-300 rounded-lg px-2 py-1.5 text-xs font-medium text-gray-700 bg-white shadow-sm"
                                        >
                                            <option value="default">Sort: Default</option>
                                            <option value="price-asc">Price: Low to High</option>
                                            <option value="price-desc">Price: High to Low</option>
                                            <option value="name-asc">Name: A to Z</option>
                                            <option value="newest">Newest First</option>
                                        </select>
                                        
                                        {/* Horizontal Filter Pills */}
                                        {filterOptions?.tag_groups?.map(group => (
                                            <button key={group.id} onClick={() => setMobileFiltersOpen(true)} className="flex items-center gap-1 border border-gray-300 rounded-lg px-2.5 py-1.5 text-xs font-medium text-gray-700 whitespace-nowrap bg-white shadow-sm">
                                                {group.name}
                                                <span className="w-3 h-3 text-[10px] flex items-center justify-center">▼</span>
                                            </button>
                                        ))}
                                    </div>
                                )}

                                <div className={isProductView ? "px-3 sm:px-0 pt-1.5 sm:pt-0 pb-10" : ""}>
                                    <div className="flex gap-4 items-start">
                                <div className="hidden lg:block w-64 flex-shrink-0">
                                    {/* Product tags as a Zepto-style vertical list.
                                        Mobile keeps the circular TagDirectory rail. */}
                                    {filterOptions?.tag_groups?.some(g => (g.tags || []).length > 0) && (
                                        <div className="mb-3 rounded-xl border border-gray-200 bg-white overflow-hidden">
                                            <TagSidebar
                                                tagGroups={filterOptions.tag_groups}
                                                selectedTags={selectedTags}
                                                untaggedCount={untaggedCount}
                                                isLoading={loadingFilters}
                                                onSelectTag={(tag) => {
                                                    const isSelected = selectedTags.includes(tag.id) || selectedTags.includes(String(tag.id));
                                                    setSelectedTags(isSelected ? [] : [tag.id]);
                                                }}
                                            />
                                        </div>
                                    )}
                                    <FilterSidebar
                                        categoryId={selectedCategory}
                                        filterOptions={filterOptions}
                                        selectedBrands={selectedBrands}
                                        selectedSubcategories={activeFilterSubcategories}
                                        selectedTags={selectedTags}
                                        priceRange={priceRange}
                                        onPriceChange={setPriceRange}
                                        onBrandChange={handleBrandFilterChange}
                                        onSubcategoryChange={handleSubcategoryFilterChange}
                                        onTagChange={handleTagFilterChange}
                                        onClearAll={clearAllFilters}
                                        isLoading={loadingFilters}
                                    />
                                </div>

                                <div className="flex-1 min-w-0">
                                    <div className="flex items-center justify-between gap-2 mb-3 px-2 sm:px-0">
                                        {selectedTags.length > 0 && selectedCategory === 'all' ? (
                                            <div className="flex items-center gap-2">
                                                <span className="text-sm font-medium text-gray-700">Viewing filtered products</span>
                                                <button
                                                    onClick={() => setSelectedTags([])}
                                                    className="text-xs bg-emerald-100 text-emerald-700 px-3 py-1.5 rounded-full hover:bg-emerald-200 transition-colors"
                                                >
                                                    Clear Filter ✕
                                                </button>
                                            </div>
                                        ) : (
                                            <span className="text-xs text-gray-500">
                                                {displayedProducts.length} product{displayedProducts.length === 1 ? '' : 's'}
                                            </span>
                                        )}
                                        <select
                                            value={sortBy}
                                            onChange={(e) => setSortBy(e.target.value)}
                                            aria-label="Sort products"
                                            className="border border-gray-300 rounded-lg px-2 py-1.5 text-xs font-medium text-gray-700 bg-white shadow-sm"
                                        >
                                            <option value="default">Sort: Default</option>
                                            <option value="price-asc">Price: Low to High</option>
                                            <option value="price-desc">Price: High to Low</option>
                                            <option value="name-asc">Name: A to Z</option>
                                            <option value="newest">Newest First</option>
                                        </select>
                                    </div>
                                    <div className="grid grid-cols-2 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-3 xl:grid-cols-4 gap-2.5 sm:gap-3 md:gap-4 pb-4">
                                        {displayedProducts.map((product, index) => (
                                            <ProductCard
                                                key={product.id}
                                                product={product}
                                                cart={cart}
                                                removeFromCart={removeFromCart}
                                                updateQuantity={updateQuantity}
                                                onAddToCart={addToCart}
                                                onViewDetails={() => selectProduct(product)}
                                                onNavigateToCategory={navigateToCategory}
                                                priority={index < 4}
                                            />
                                        ))}
                                    </div>

                                    {displayedProducts.length === 0 && (!allLoaded || loadingServerFilter) && (
                                        <div className="text-center py-12 sm:py-16">
                                            <div className="w-12 h-12 sm:w-16 sm:h-16 border-4 border-gray-200 border-t-emerald-600 rounded-full mx-auto mb-3 animate-spin" />
                                            <p className="text-sm sm:text-base text-gray-500">Loading products…</p>
                                            <p className="text-xs text-gray-400 mt-1">
                                                Filters apply once the full catalogue has loaded.
                                            </p>
                                        </div>
                                    )}

                                    {displayedProducts.length === 0 && allLoaded && !loadingServerFilter && (
                                        <div className="text-center py-12 sm:py-16">
                                            <Package className="w-12 h-12 sm:w-16 sm:h-16 text-gray-300 mx-auto mb-3" />
                                            <p className="text-sm sm:text-base text-gray-500">No products found</p>
                                        </div>
                                    )}
                                </div>
                            </div>
                            </div>
                            </div>
                        </div>
                    )}
                </>
            )}
        </>
    );
}

// Skeleton shown in the mobile tag rail while the correct (scope-specific) tags load.
// Prevents the previous category's tags from flashing before the new ones arrive.
function TagDirectorySkeleton() {
    return (
        <div className="flex flex-col w-full animate-pulse">
            {[0, 1, 2, 3, 4, 5, 6].map((i) => (
                <div key={i} className="relative flex flex-col items-center gap-1 px-1 py-2.5">
                    <div className="h-12 w-12 rounded-xl bg-gray-200" />
                    <div className="h-2.5 w-10 rounded bg-gray-200" />
                </div>
            ))}
        </div>
    );
}
