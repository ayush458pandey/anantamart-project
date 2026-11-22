import React from 'react';
import { Tag, LayoutGrid, ChevronRight } from 'lucide-react';
import { getOptimizedImageUrl } from '../utils/imageUtils';
import { UNTAGGED_TAG_ID } from '../utils/tagConstants';

/**
 * TagSidebar
 *
 * Zepto-style vertical product-tag list for desktop. Tags are grouped by their
 * TagGroup (e.g. "Kitchen", "Business Type") so a group's options read as one
 * block, with the active tag highlighted.
 *
 * Desktop only by design — the caller renders this inside a `hidden lg:block`
 * wrapper. Mobile keeps the existing circular TagDirectory rail.
 */
export default function TagSidebar({
    tagGroups = [],
    selectedTags = [],
    untaggedCount = 0,
    onSelectTag,
    isLoading = false,
    title = 'Browse by Tag',
}) {
    const isSelected = (id) =>
        selectedTags.includes(id) || selectedTags.includes(String(id));

    if (isLoading) {
        return (
            <div className="w-full animate-pulse space-y-1 p-3">
                {[1, 2, 3, 4, 5].map((i) => (
                    <div key={i} className="flex items-center gap-3 py-2">
                        <div className="w-8 h-8 rounded-lg bg-gray-100 flex-shrink-0" />
                        <div className="flex-1 space-y-1.5">
                            <div className="h-3 w-2/3 rounded bg-gray-100" />
                            <div className="h-2.5 w-8 rounded bg-gray-100" />
                        </div>
                    </div>
                ))}
            </div>
        );
    }

    const groups = (tagGroups || []).filter((g) => (g.tags || []).length > 0);
    const hasAnything = groups.length > 0 || untaggedCount > 0;

    if (!hasAnything) {
        return (
            <div className="px-3 py-6 text-center">
                <Tag className="w-8 h-8 text-gray-300 mx-auto mb-2" />
                <p className="text-xs text-gray-500">No tags for this category</p>
            </div>
        );
    }

    const renderRow = ({ key, label, count, active, imageUrl, onClick }) => (
        <li key={key}>
            <button
                onClick={onClick}
                aria-current={active ? 'true' : undefined}
                className={`group flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left transition-colors ${
                    active
                        ? 'bg-emerald-50 text-emerald-800'
                        : 'text-gray-700 hover:bg-gray-50'
                }`}
            >
                <span
                    className={`flex h-8 w-8 flex-shrink-0 items-center justify-center overflow-hidden rounded-lg border bg-white ${
                        active ? 'border-emerald-200' : 'border-gray-200'
                    }`}
                >
                    {imageUrl ? (
                        <img
                            src={getOptimizedImageUrl(imageUrl, { width: 64 })}
                            alt=""
                            width="32"
                            height="32"
                            className="h-full w-full object-cover"
                            loading="lazy"
                            decoding="async"
                        />
                    ) : (
                        <Tag
                            className={`h-3.5 w-3.5 ${
                                active ? 'text-emerald-600' : 'text-gray-400'
                            }`}
                        />
                    )}
                </span>

                <span className="min-w-0 flex-1">
                    <span
                        className={`block truncate text-sm ${
                            active ? 'font-semibold' : 'font-medium'
                        }`}
                    >
                        {label}
                    </span>
                    {typeof count === 'number' && (
                        <span className="block text-[11px] text-gray-500">
                            {count} {count === 1 ? 'item' : 'items'}
                        </span>
                    )}
                </span>

                <ChevronRight
                    className={`h-4 w-4 flex-shrink-0 ${
                        active
                            ? 'text-emerald-600'
                            : 'text-gray-300 group-hover:translate-x-0.5'
                    }`}
                />
            </button>
        </li>
    );

    return (
        <nav aria-label={title} className="w-full">
            <div className="px-3 pb-2">
                <h3 className="text-xs font-bold uppercase tracking-wider text-gray-500">
                    {title}
                </h3>
            </div>

            <ul className="space-y-0.5">
                {/* "Others" keeps untagged products reachable once a tag is applied. */}
                {untaggedCount > 0 &&
                    renderRow({
                        key: UNTAGGED_TAG_ID,
                        label: 'Others',
                        count: untaggedCount,
                        active: isSelected(UNTAGGED_TAG_ID),
                        onClick: () => onSelectTag?.({ id: UNTAGGED_TAG_ID, name: 'Others' }),
                    })}
            </ul>

            {groups.map((group) => (
                <div key={group.id} className="mt-3">
                    <div className="px-3 pb-1">
                        <span className="text-[11px] font-semibold uppercase tracking-wide text-gray-400">
                            {group.name}
                        </span>
                    </div>
                    <ul className="space-y-0.5">
                        {group.tags.map((tag) =>
                            renderRow({
                                key: tag.id,
                                label: tag.name,
                                count: tag.product_count,
                                active: isSelected(tag.id),
                                imageUrl: tag.image_url || tag.image,
                                onClick: () => onSelectTag?.(tag),
                            })
                        )}
                    </ul>
                </div>
            ))}
        </nav>
    );
}
