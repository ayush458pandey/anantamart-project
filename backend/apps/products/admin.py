from collections import OrderedDict

from django import forms
from django.contrib import admin
from django.contrib import messages
from django.core.cache import cache
from django.db.models import Q
from django.shortcuts import render
from django.urls import reverse
from django.utils.html import format_html, format_html_join
from .models import Category, Product, PriceTier, ProductImage, Subcategory, Brand, TagGroup, ProductTag, ProductVariant


class ProductAdminForm(forms.ModelForm):
    """Enforces the lowercase SKU standard for objects created in the admin.

    The admin uses a ModelForm and bypasses ProductWriteSerializer, so without
    this the SKU would keep whatever casing was typed. Normalisation applies to
    NEW objects only: editing an existing product never rewrites its stored SKU.
    """

    class Meta:
        model = Product
        fields = '__all__'

    def clean_sku(self):
        value = (self.cleaned_data.get('sku') or '').strip()
        if not value:
            raise forms.ValidationError('SKU is required.')

        # Existing rows keep their casing; only new SKUs are normalised.
        if self.instance.pk is None:
            value = value.lower()

        clash = Product.objects.filter(sku__iexact=value)
        if self.instance.pk is not None:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise forms.ValidationError(
                f"A product with SKU '{value}' already exists."
            )
        return value


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'short_name', 'is_active', 'created_at']
    list_filter = ['is_active']
    search_fields = ['name', 'short_name', 'description']
    list_editable = ['is_active']
    actions = ['activate_categories', 'deactivate_categories']

    @admin.action(description="✅ Activate selected categories")
    def activate_categories(self, request, queryset):
        updated = queryset.update(is_active=True)
        self._clear_category_cache()
        self.message_user(request, f"Activated {updated} category(ies).", messages.SUCCESS)

    @admin.action(description="🚫 Deactivate selected categories (hide from storefront)")
    def deactivate_categories(self, request, queryset):
        updated = queryset.update(is_active=False)
        self._clear_category_cache()
        self.message_user(
            request,
            f"Deactivated {updated} category(ies). Their products are hidden from the storefront.",
            messages.SUCCESS,
        )

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        self._clear_category_cache()

    def delete_model(self, request, obj):
        super().delete_model(request, obj)
        self._clear_category_cache()

    def delete_queryset(self, request, queryset):
        super().delete_queryset(request, queryset)
        self._clear_category_cache()

    @staticmethod
    def _clear_category_cache():
        """Drop the cached /categories/ response so changes show immediately."""
        cache.clear()

@admin.register(Subcategory)
class SubcategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'category', 'is_active', 'created_at']
    list_select_related = ['category']
    list_filter = ['category', 'is_active']
    search_fields = ['name', 'description', 'category__name']
    list_editable = ['is_active']
    fields = ['name', 'category', 'description', 'image', 'icon_name', 'is_active']

class BrandProductInline(admin.TabularInline):
    """Read-only list of the products linked to a brand.

    Products reach a brand two ways: the ``brand_ref`` FK (current) and the
    legacy ``brand`` text field (kept for backward compatibility). Both are
    shown so a brand never looks empty just because a product was linked
    through the old field.
    """
    model = Product
    extra = 0
    can_delete = False
    fields = ['product_name', 'sku', 'category', 'stock', 'is_active']
    readonly_fields = ['product_name', 'sku', 'category', 'stock', 'is_active']
    verbose_name = 'Product'
    verbose_name_plural = 'Products in this brand'

    def get_formset(self, request, obj=None, **kwargs):
        # Remember the brand so get_queryset can scope the inline to it.
        self.parent_obj = obj
        return super().get_formset(request, obj, **kwargs)

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        brand = getattr(self, 'parent_obj', None)
        if brand is None:
            return queryset.none()
        return queryset.filter(
            Q(brand_ref=brand) |
            Q(brand_ref__isnull=True, brand__iexact=brand.name)
        ).select_related('category')

    @admin.display(description='Product')
    def product_name(self, obj):
        url = reverse('admin:products_product_change', args=[obj.pk])
        return format_html('<a href="{}">{}</a>', url, obj.name)

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'is_active', 'created_at']
    list_filter = ['is_active']
    search_fields = ['name', 'description']
    list_editable = ['is_active']
    prepopulated_fields = {'slug': ('name',)}
    fields = ['name', 'slug', 'logo', 'description', 'is_active']
    inlines = [BrandProductInline]

class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1
    fields = ['image', 'image_size_display', 'order', 'is_primary', 'alt_text']
    readonly_fields = ['image_size_display']

    def image_size_display(self, obj):
        if obj.image:
            try:
                size_kb = obj.image.size / 1024
                return f"{size_kb:.2f} KB"
            except Exception:
                return "Unknown"
        return "-"
    image_size_display.short_description = 'Size'

class PriceTierInline(admin.TabularInline):
    model = PriceTier
    extra = 1
    fields = ['min_quantity', 'max_quantity', 'price']


class ProductVariantInline(admin.TabularInline):
    model = ProductVariant
    extra = 0
    fields = [
        'variant_type', 'name', 'sku', 'base_price', 'mrp',
        'stock', 'stock_status', 'moq', 'case_size',
        'image', 'hex_color', 'sort_order', 'is_active',
    ]
    ordering = ['variant_type', 'sort_order', 'id']
    verbose_name = 'Variant option'
    verbose_name_plural = 'Variant options'
    # Keep "variant_type" IDENTICAL for every option of the same dimension.
    #   variant_type = the DIMENSION  ->  'Size'   (or 'Colour')
    #   name         = the OPTION      ->  '10"'
    # Each option shows on the storefront as one selectable row with its own price.
    help_text = (
        "Group by dimension: use the SAME variant_type for every option of a set "
        "(e.g. all rows 'Size'), and put the option in 'name' (e.g. 10\", 11\", 12\")."
    )

@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    form = ProductAdminForm

    # 🟢 Added 'hsn_code' to the list view
    list_display = ['name', 'sku', 'brand_ref', 'category', 'subcategory', 'base_price', 'purchase_price', 'price_on_request', 'tax_rate', 'hsn_code', 'stock', 'stock_status', 'is_active']
    list_select_related = ['category', 'subcategory', 'subcategory__category', 'brand_ref']
    
    list_filter = ['category', 'subcategory', 'brand_ref', 'is_active', 'stock_status', 'tax_rate', 'dietary_preference', 'price_on_request']
    
    # 🟢 Added 'hsn_code' to search (so you can search by it)
    search_fields = ['name', 'sku', 'hsn_code', 'brand', 'brand_ref__name', 'description']
    
    list_editable = ['stock', 'is_active', 'base_price', 'tax_rate', 'price_on_request']
    
    readonly_fields = ['created_at', 'updated_at', 'image_size_display']
    
    actions = ['bulk_update_subcategory', 'bulk_add_tags', 'bulk_remove_tags']
    
    def image_size_display(self, obj):
        if obj.image:
            try:
                size_kb = obj.image.size / 1024
                return f"{size_kb:.2f} KB"
            except Exception:
                return "Unknown size"
        return "No image"
    image_size_display.short_description = 'Main Image Size'
    
    # --- BULK ACTION: Assign Subcategory ---
    @admin.action(description="🔄 Assign subcategory to selected products")
    def bulk_update_subcategory(self, request, queryset):
        if 'apply' in request.POST:
            category_id = request.POST.get('category')
            subcategory_id = request.POST.get('subcategory')
            
            updated_fields = []
            
            if category_id:
                try:
                    new_category = Category.objects.get(pk=category_id)
                    queryset.update(category=new_category)
                    updated_fields.append(f"category → {new_category.name}")
                except Category.DoesNotExist:
                    self.message_user(request, "Selected category not found.", messages.ERROR)
                    return
            
            if subcategory_id:
                try:
                    new_subcategory = Subcategory.objects.get(pk=subcategory_id)
                    queryset.update(subcategory=new_subcategory)
                    # Also update category to match the subcategory's parent
                    if not category_id:
                        queryset.update(category=new_subcategory.category)
                        updated_fields.append(f"category → {new_subcategory.category.name}")
                    updated_fields.append(f"subcategory → {new_subcategory.name}")
                except Subcategory.DoesNotExist:
                    self.message_user(request, "Selected subcategory not found.", messages.ERROR)
                    return
            
            if updated_fields:
                count = queryset.count()
                changes = ', '.join(updated_fields)
                self.message_user(
                    request,
                    f"✅ Successfully updated {count} product(s): {changes}",
                    messages.SUCCESS
                )
            else:
                self.message_user(request, "No changes were made — nothing was selected.", messages.WARNING)
            return
        
        products = queryset.select_related('category', 'subcategory')
        categories = Category.objects.filter(is_active=True).order_by('name')
        subcategories = Subcategory.objects.filter(is_active=True).select_related('category').order_by('category__name', 'name')
        
        return render(request, 'admin/products/bulk_update_subcategory.html', {
            'products': products,
            'categories': categories,
            'subcategories': subcategories,
            'title': 'Bulk Update Subcategory',
        })
    
    # --- BULK ACTION: Add Tags ---
    @admin.action(description="🏷️ Add tags to selected products")
    def bulk_add_tags(self, request, queryset):
        if 'apply' in request.POST:
            tag_ids = request.POST.getlist('tags')
            if tag_ids:
                tags = ProductTag.objects.filter(pk__in=tag_ids)
                count = 0
                for product in queryset:
                    product.tags.add(*tags)
                    count += 1
                tag_names = ', '.join(t.name for t in tags)
                self.message_user(
                    request,
                    f"✅ Added tags [{tag_names}] to {count} product(s).",
                    messages.SUCCESS
                )
            else:
                self.message_user(request, "No tags were selected.", messages.WARNING)
            return
        
        products = queryset.prefetch_related('tags')
        tags_by_group = self._get_tags_by_group()
        
        return render(request, 'admin/products/bulk_update_tags.html', {
            'products': products,
            'tags_by_group': tags_by_group,
            'mode': 'Add',
            'title': 'Bulk Add Tags',
        })
    
    # --- BULK ACTION: Remove Tags ---
    @admin.action(description="🗑️ Remove tags from selected products")
    def bulk_remove_tags(self, request, queryset):
        if 'apply' in request.POST:
            tag_ids = request.POST.getlist('tags')
            if tag_ids:
                tags = ProductTag.objects.filter(pk__in=tag_ids)
                count = 0
                for product in queryset:
                    product.tags.remove(*tags)
                    count += 1
                tag_names = ', '.join(t.name for t in tags)
                self.message_user(
                    request,
                    f"✅ Removed tags [{tag_names}] from {count} product(s).",
                    messages.SUCCESS
                )
            else:
                self.message_user(request, "No tags were selected.", messages.WARNING)
            return
        
        products = queryset.prefetch_related('tags')
        tags_by_group = self._get_tags_by_group()
        
        return render(request, 'admin/products/bulk_update_tags.html', {
            'products': products,
            'tags_by_group': tags_by_group,
            'mode': 'Remove',
            'title': 'Bulk Remove Tags',
        })
    
    def _get_tags_by_group(self):
        """Helper: returns an OrderedDict of group_name -> [tags] for template rendering."""
        all_tags = ProductTag.objects.filter(is_active=True).select_related('group').order_by('group__display_order', 'group__name', 'display_order', 'name')
        tags_by_group = OrderedDict()
        for tag in all_tags:
            group_name = tag.group.name if tag.group else 'Ungrouped'
            tags_by_group.setdefault(group_name, []).append(tag)
        return tags_by_group
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('name', 'sku', 'category', 'subcategory', 'extra_subcategories', 'description', 'tags', 'is_active')
        }),
        ('Product Details', {
            'fields': ('brand_ref', 'product_type', 'available_colors', 'key_features', 'ingredients', 
                       'packaging_type', 'dietary_preference', 'unit', 'weight')
        }),
        ('Usage & Storage', {
            'fields': ('usage_recommendation', 'storage_instruction')
        }),
        ('Pricing', {
            # 🟢 ADDED hsn_code HERE (It will appear right below tax_rate)
            'fields': ('mrp', 'base_price', 'purchase_price', 'price_on_request', 'tax_rate', 'hsn_code')
        }),
        ('Stock', {
            'fields': ('stock', 'stock_status', 'moq', 'case_size')
        }),
        ('Images', {
            'fields': ('image', 'image_size_display')
        }),
        ('Legacy Fields', {
            'fields': ('brand',),
            'classes': ('collapse',),
            'description': 'Legacy brand field - Use "Brand ref" above instead. This field is kept for backward compatibility only.'
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    inlines = [ProductImageInline, PriceTierInline, ProductVariantInline]
    filter_horizontal = ['tags', 'extra_subcategories']

@admin.register(ProductImage)
class ProductImageAdmin(admin.ModelAdmin):
    list_display = ['product', 'image_size_display', 'order', 'is_primary', 'created_at']
    list_select_related = ['product']
    list_filter = ['is_primary', 'created_at']
    search_fields = ['product__name', 'alt_text']
    list_editable = ['order', 'is_primary']
    readonly_fields = ['image_size_display']

    def image_size_display(self, obj):
        if obj.image:
            try:
                size_kb = obj.image.size / 1024
                return f"{size_kb:.2f} KB"
            except Exception:
                return "Unknown"
        return "-"
    image_size_display.short_description = 'Size'


class ProductVariantAdminForm(forms.ModelForm):
    """Lowercase variant SKUs too, matching ProductWriteSerializer.

    Variant SKUs are optional (blank falls back to the parent SKU), so a blank
    value is accepted. Editing an existing variant keeps its stored value.
    """

    class Meta:
        model = ProductVariant
        fields = '__all__'

    def clean_sku(self):
        value = (self.cleaned_data.get('sku') or '').strip()
        if not value:
            return ''
        if self.instance.pk is None:
            value = value.lower()

        clash = ProductVariant.objects.filter(sku__iexact=value)
        if self.instance.pk is not None:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise forms.ValidationError(
                f"A variant with SKU '{value}' already exists."
            )
        return value


@admin.register(PriceTier)
class PriceTierAdmin(admin.ModelAdmin):
    list_display = ['product', 'min_quantity', 'max_quantity', 'price']
    list_select_related = ['product']
    list_filter = ['product__category']
    search_fields = ['product__name']


class ProductTagInline(admin.StackedInline):
    model = ProductTag
    extra = 1
    prepopulated_fields = {'slug': ('name',)}
    fields = ['name', 'slug', 'subcategories', 'display_order', 'is_active']
    filter_horizontal = ['subcategories']


@admin.register(TagGroup)
class TagGroupAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'display_order', 'is_active']
    list_editable = ['display_order', 'is_active']
    prepopulated_fields = {'slug': ('name',)}
    filter_horizontal = ['categories']
    inlines = [ProductTagInline]
    search_fields = ['name']


@admin.register(ProductTag)
class ProductTagAdmin(admin.ModelAdmin):
    list_display = ['name', 'group', 'slug', 'display_order', 'is_active']
    list_select_related = ['group']
    list_filter = ['group', 'is_active']
    list_editable = ['display_order', 'is_active']
    prepopulated_fields = {'slug': ('name',)}
    search_fields = ['name', 'group__name']
    filter_horizontal = ['subcategories']


@admin.register(ProductVariant)
class ProductVariantAdmin(admin.ModelAdmin):
    form = ProductVariantAdminForm

    list_display = [
        'product', 'variant_type', 'name', 'effective_sku_display',
        'base_price', 'mrp', 'stock', 'stock_status', 'moq', 'is_active',
    ]
    list_select_related = ['product']
    list_filter = ['variant_type', 'is_active', 'stock_status', 'product__category']
    search_fields = ['name', 'sku', 'product__name', 'product__sku']
    list_editable = ['base_price', 'stock', 'is_active']
    autocomplete_fields = ['product']
    fieldsets = (
        ('Variant', {
            'fields': ('product', 'variant_type', 'name', 'sku', 'sort_order', 'is_active')
        }),
        ('Pricing (leave blank to inherit from product)', {
            'fields': ('base_price', 'mrp')
        }),
        ('Stock & Ordering', {
            'fields': ('stock', 'stock_status', 'moq', 'case_size')
        }),
        ('Presentation', {
            'fields': ('image', 'hex_color')
        }),
    )

    @admin.display(description='SKU', ordering='sku')
    def effective_sku_display(self, obj):
        return obj.effective_sku
