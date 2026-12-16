import React from 'react';
import { Tag, LayoutGrid } from 'lucide-react';
import { getImageSrcSet, getOptimizedImageUrl } from '../utils/imageUtils';
import { UNTAGGED_TAG_ID } from '../utils/tagConstants';

const TagDirectory = ({ tags, onSelectTag, selectedTags = [], untaggedCount = 0 }) => {
    const hasTags = Boolean(tags && tags.length > 0);
    const isUntaggedActive = selectedTags.includes(UNTAGGED_TAG_ID);

    const renderItem = ({ key, label, active, image, icon: Icon, onClick, index = 0 }) => (
        <button
            key={key}
            type="button"
            onClick={onClick}
            aria-current={active ? 'true' : undefined}
            className={`relative flex w-full flex-col items-center gap-1 px-1 py-2.5 transition-colors ${
                active ? 'bg-emerald-50' : 'active:bg-gray-50'
            }`}
        >
            {active && (
                <span className="absolute inset-y-0 left-0 w-[3px] rounded-r bg-emerald-600" />
            )}

            {image ? (
                <img
                    src={getOptimizedImageUrl(image, { width: 112 })}
                    srcSet={getImageSrcSet(image, [56, 112])}
                    sizes="48px"
                    alt=""
                    className="h-12 w-12 rounded-xl object-cover"
                    loading={index < 8 ? 'eager' : 'lazy'}
                    fetchPriority={index < 8 ? 'high' : 'auto'}
                />
            ) : (
                <span className="flex h-12 w-12 items-center justify-center">
                    <Icon
                        className={`h-6 w-6 ${active ? 'text-emerald-600' : 'text-gray-400'}`}
                    />
                </span>
            )}

            <span
                className={`w-full text-center text-[10px] leading-tight ${
                    active ? 'font-semibold text-emerald-700' : 'font-medium text-gray-600'
                }`}
            >
                {label}
            </span>
        </button>
    );

    return (
        <div className="flex w-full flex-col bg-white">
            {/* "Others" lists products in this subcategory that carry no tags, so
                they stay reachable once a tag filter is applied. */}
            {untaggedCount > 0 &&
                renderItem({
                    key: UNTAGGED_TAG_ID,
                    label: 'Others',
                    active: isUntaggedActive,
                    icon: LayoutGrid,
                    onClick: () => onSelectTag({ id: UNTAGGED_TAG_ID, name: 'Others' }),
                })}

            {hasTags &&
                tags.map((tag, index) => {
                    const isActive =
                        selectedTags.includes(tag.id) || selectedTags.includes(String(tag.id));

                    return renderItem({
                        key: tag.id,
                        label: tag.name,
                        active: isActive,
                        image: tag.image,
                        icon: Tag,
                        index,
                        onClick: () => onSelectTag(tag),
                    });
                })}

            {(!tags || tags.length === 0) && (
                <div className="flex flex-col items-center py-4 text-gray-400">
                    <span className="px-2 text-center text-[10px]">No options</span>
                </div>
            )}
        </div>
    );
};

export default TagDirectory;