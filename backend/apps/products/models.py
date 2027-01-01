from django.core.cache import cache
from django.db import models
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.utils.text import slugify
from decimal import Decimal

class Category(models.Model):
    name = models.CharField(max_length=100)
    short_name = models.CharField(max_length=50, blank=True, default='', help_text="Short display name for mobile (e.g. 'Hotel & Kitchen'). Falls back to full name if blank.")
    description = models.TextField(blank=True)
    # Changed from CharField to ImageField
    image = models.ImageField(upload_to='categories/', null=True, blank=True, help_text="Category Image")
    icon = models.CharField(max_length=50, blank=True, help_text="Icon name (optional)")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        verbose_name_plural = 'Categories'
        ordering = ['name']
    
    def __str__(self):
        return self.name

class Subcategory(models.Model):
    name = models.CharField(max_length=100)
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='subcategories')
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to='subcategories/', null=True, blank=True, help_text="Subcategory icon/image")
    icon_name = models.CharField(max_length=50, blank=True, help_text="Fallback icon name")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        verbose_name_plural = 'Subcategories'
        ordering = ['name']
        unique_together = ['category', 'name']
    
    def __str__(self):
        return f"{self.category.name} - {self.name}"

class Brand(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=100, unique=True, blank=True)
    logo = models.ImageField(upload_to='brands/', null=True, blank=True, help_text="Brand logo")
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['name']
    
    def __str__(self):
        return self.name
    
    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

class Product(models.Model):
    STOCK_STATUS_CHOICES = [
        ('in-stock', 'In Stock'),
        ('low-stock', 'Low Stock'),
        ('out-of-stock', 'Out of Stock'),
    ]

    TAX_SLAB_CHOICES = [
        (Decimal('0.00'), '0% (Exempt)'),
        (Decimal('5.00'), '5% (Essentials)'),
        (Decimal('18.00'), '18% (Standard)'),
        (Decimal('40.00'), '40% (Luxury/Demerit)'),
    ]
    
    name = models.CharField(max_length=255)
    slug = models.SlugField(max_length=280, unique=True, blank=True)
    sku = models.CharField(max_length=100, unique=True)
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='products')
    subcategory = models.ForeignKey(Subcategory, on_delete=models.SET_NULL, related_name='products', null=True, blank=True)
    description = models.TextField()
    
    brand = models.CharField(max_length=100, default='Generic', blank=True)
    brand_ref = models.ForeignKey(Brand, on_delete=models.SET_NULL, related_name='products', null=True, blank=True, verbose_name="Brand")
    product_type = models.CharField(max_length=100, default='Standard', blank=True)
    key_features = models.TextField(blank=True, help_text="One feature per line")
    ingredients = models.TextField(blank=True)
    packaging_type = models.CharField(max_length=100, blank=True)
    dietary_preference = models.CharField(max_length=50, blank=True, help_text="Veg/Non-Veg/Vegan")
    storage_instruction = models.TextField(blank=True)
    usage_recommendation = models.TextField(blank=True)
    unit = models.CharField(max_length=50, default='1 pack', blank=True)
    weight = models.CharField(max_length=50, blank=True, help_text="e.g., 500 ml, 1 kg")
    
    image = models.ImageField(upload_to='products/', null=True, blank=True)
    
    # --- UPDATED: MRP IS NOW OPTIONAL ---
    mrp = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    # ------------------------------------

    base_price = models.DecimalField(max_digits=10, decimal_places=2)
    purchase_price = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True,
        help_text="Cost/wholesale price paid to supplier (internal only, not shown to customers)"
    )
    price_on_request = models.BooleanField(
        default=False,
        help_text="Hide the price on the storefront and show 'Ask for Price' instead",
    )
    
    tax_rate = models.DecimalField(
        max_digits=5, 
        decimal_places=2, 
        choices=TAX_SLAB_CHOICES, 
        default=Decimal('18.00'), 
        help_text="Select applicable GST Slab"
    )

    hsn_code = models.CharField(
        max_length=20, 
        blank=True, 
        null=True, 
        help_text="Harmonized System of Nomenclature code for GST"
    )

    # Simple Color Options (Comma separated e.g. "Red, Blue, Green")
    available_colors = models.TextField(blank=True, help_text="Comma separated colors (e.g. Red, Blue, #FF0000)")
    
    stock = models.PositiveIntegerField(default=0)
    stock_status = models.CharField(max_length=20, choices=STOCK_STATUS_CHOICES, default='in-stock')
    
    moq = models.PositiveIntegerField(default=1, help_text="Minimum Order Quantity")
    case_size = models.PositiveIntegerField(default=1, help_text="Units per case")
    
    is_active = models.BooleanField(default=True)
    has_variants = models.BooleanField(default=False, help_text="Does this product have variants?")
    # Provenance: set only when an AI token submitted this product. NULL means
    # the product was created by a human (admin, import or storefront flow), so
    # the AI Drafts screen can exclude it.
    source_token = models.ForeignKey(
        'ai_access.AIAccessToken', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='drafts',
        help_text="AI token that submitted this draft, if any.",
    )
    # Review state for AI-submitted drafts. NULL means "not an AI draft", which
    # is what keeps manually created inactive products out of the review screen.
    draft_status = models.CharField(
        max_length=10,
        choices=[
            ('pending', 'Pending review'),
            ('approved', 'Approved'),
            ('rejected', 'Rejected'),
        ],
        null=True, blank=True,
        help_text="Review state. Only set for AI-submitted drafts.",
    )
    variant_display_type = models.CharField(max_length=50, default='dropdown', blank=True, help_text="How to display variants")
    tags = models.ManyToManyField('ProductTag', blank=True, related_name='products', help_text="Filterable attribute tags")
    extra_subcategories = models.ManyToManyField(
        Subcategory, blank=True, related_name='extra_products',
        help_text="Also list this product under these subcategories. "
                  "The Subcategory field above stays the product's home subcategory.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-created_at']
        indexes = [
            # The review screen always filters on these two columns together.
            models.Index(
                fields=['draft_status', 'source_token'],
                name='product_draft_review_idx',
            ),
        ]
    
    def __str__(self):
        return self.name
    
    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.name)[:250] or 'product'
            slug = base_slug
            counter = 1
            # Ensure uniqueness (append -2, -3, ... on collision)
            while Product.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                counter += 1
                slug = f"{base_slug}-{counter}"
            self.slug = slug
        self.stock_status = self._derive_stock_status(self.stock)
        super().save(*args, **kwargs)

    @staticmethod
    def _derive_stock_status(stock):
        """Keep stock_status in sync with stock so the two cannot drift."""
        if stock == 0:
            return 'out-of-stock'
        if stock <= 5:
            return 'low-stock'
        return 'in-stock'
    
    @property
    def discount_percentage(self):
        if self.mrp and self.mrp > 0:
            return round(((self.mrp - self.base_price) / self.mrp) * 100)
        return 0

class ProductImage(models.Model):
    SOURCE_WEB = 'web'
    SOURCE_GENERATED = 'generated'
    SOURCE_USER = 'user'
    SOURCE_CHOICES = [
        (SOURCE_WEB, 'Found on the web'),
        (SOURCE_GENERATED, 'AI generated'),
        (SOURCE_USER, 'Supplied by the operator'),
    ]

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='images')
    image = models.ImageField(upload_to='products/gallery/')
    order = models.PositiveIntegerField(default=0, help_text="Display order")
    is_primary = models.BooleanField(default=False, help_text="Main product image")
    alt_text = models.CharField(max_length=255, blank=True)

    # --- Provenance for AI-submitted images -------------------------------
    # source_url is metadata for human review only. It is never fetched by the
    # backend: the AI uploads the bytes, so there is no SSRF surface here.
    source_url = models.URLField(
        max_length=500, blank=True,
        help_text="Where the image came from. Recorded for review, never fetched.",
    )
    source_kind = models.CharField(
        max_length=16, choices=SOURCE_CHOICES, blank=True,
        help_text="How the image was obtained.",
    )
    uploaded_by_token = models.ForeignKey(
        'ai_access.AIAccessToken', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='uploaded_images',
        help_text="Set when an AI token uploaded this image.",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['order', 'created_at']
        verbose_name = 'Product Image'
        verbose_name_plural = 'Product Images'
    
    def __str__(self):
        return f"Image {self.order} for {self.product.name}"
    
    def save(self, *args, **kwargs):
        if self.is_primary:
            ProductImage.objects.filter(product=self.product, is_primary=True).exclude(id=self.id).update(is_primary=False)
        super().save(*args, **kwargs)

class PriceTier(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='tiers')
    min_quantity = models.PositiveIntegerField()
    max_quantity = models.PositiveIntegerField(null=True, blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    
    class Meta:
        ordering = ['min_quantity']
        verbose_name = 'Price Tier'
        verbose_name_plural = 'Price Tiers'
    
    def __str__(self):
        if self.max_quantity:
            return f"{self.min_quantity}-{self.max_quantity} units: ₹{self.price}"
        return f"{self.min_quantity}+ units: ₹{self.price}"


class TagGroup(models.Model):
    """A filter dimension: 'Use Case', 'Material', 'Size', etc."""
    name = models.CharField(max_length=100, help_text="Display name, e.g. 'Use Case'")
    slug = models.SlugField(max_length=100, unique=True, blank=True)
    categories = models.ManyToManyField(
        Category, blank=True, related_name='tag_groups',
        help_text="Which categories this filter group applies to. Leave empty for all."
    )
    display_order = models.PositiveIntegerField(default=0, help_text="Order in filter sidebar")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['display_order', 'name']
        verbose_name = 'Tag Group'
        verbose_name_plural = 'Tag Groups'

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


class ProductTag(models.Model):
    """A specific tag value: 'Kitchen', 'Stainless Steel', 'Large', etc."""
    group = models.ForeignKey(
        TagGroup, on_delete=models.SET_NULL, related_name='tags',
        null=True, blank=True, help_text="Optional grouping for sidebar display"
    )
    subcategories = models.ManyToManyField(
        Subcategory, blank=True, related_name='tag_options',
        help_text="Which subcategories this tag applies to. Leave empty for all in the category."
    )
    name = models.CharField(max_length=100, help_text="Display name, e.g. 'Kitchen'")
    image = models.ImageField(upload_to='tags/', null=True, blank=True, help_text="Optional icon/image for the tag")
    slug = models.SlugField(max_length=100, unique=True, blank=True)
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['display_order', 'name']
        verbose_name = 'Product Tag'
        verbose_name_plural = 'Product Tags'

    def __str__(self):
        prefix = self.group.name if self.group else 'Ungrouped'
        return f"{prefix}: {self.name}"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


class ProductVariant(models.Model):
    """
    A purchasable variation of a product that can differ in price, image and stock.

    Supports multiple variant dimensions (e.g. "Size" and "Colour") on the same
    product by using `variant_type` to group options.

        Jupiter Scissors
          ├─ Size:   10"  ₹120   [image]
          ├─ Size:   11"  ₹140   [image]
          ├─ Size:   12"  ₹160   [image]
          └─ Colour: Red / Blue  (hex swatch, uses parent price)

    Any field left blank/NULL falls back to the parent Product's value, so you
    only override what actually changes per variant.
    """
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='variants')

    variant_type = models.CharField(
        max_length=50, default='Size', blank=True,
        help_text="Dimension this option belongs to, e.g. 'Size' or 'Colour'"
    )
    name = models.CharField(max_length=100, help_text="Option label, e.g. '10\"' or 'Red'")
    sku = models.CharField(
        max_length=120, blank=True, default='',
        help_text="Optional variant-level SKU (falls back to parent SKU)"
    )

    # --- Price overrides (NULL = inherit from parent product) ---
    base_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    mrp = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    # --- Stock / ordering overrides ---
    stock = models.PositiveIntegerField(default=0)
    stock_status = models.CharField(
        max_length=20,
        choices=Product.STOCK_STATUS_CHOICES,
        default='in-stock',
    )
    moq = models.PositiveIntegerField(default=1, help_text="Minimum Order Quantity")
    case_size = models.PositiveIntegerField(default=1, help_text="Units per case")

    # --- Presentation ---
    image = models.ImageField(
        upload_to='variants/', null=True, blank=True,
        help_text="Variant-specific image (falls back to parent product image)"
    )
    hex_color = models.CharField(
        max_length=20, blank=True, default='',
        help_text="Optional colour hex for swatches, e.g. #FF0000"
    )
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['variant_type', 'sort_order', 'id']
        unique_together = ['product', 'variant_type', 'name']
        verbose_name = 'Product Variant'
        verbose_name_plural = 'Product Variants'

    def __str__(self):
        return f"{self.product.name} — {self.variant_type}: {self.name}"

    def save(self, *args, **kwargs):
        self.stock_status = Product._derive_stock_status(self.stock)
        super().save(*args, **kwargs)

    # --- Effective values with fallback to the parent product ---
    @property
    def effective_base_price(self):
        return self.base_price if self.base_price is not None else self.product.base_price

    @property
    def effective_mrp(self):
        if self.mrp is not None:
            return self.mrp
        return self.product.mrp

    @property
    def effective_sku(self):
        return self.sku or self.product.sku

    @property
    def effective_moq(self):
        return self.moq or self.product.moq

    @property
    def effective_case_size(self):
        return self.case_size or self.product.case_size

    @property
    def discount_percentage(self):
        mrp = self.effective_mrp
        if mrp and mrp > 0:
            return round(((mrp - self.effective_base_price) / mrp) * 100)
        return 0


# --- Cache invalidation -----------------------------------------------------
# The storefront caches /categories/, /products/, /brands/, /subcategories/ and
# /tag-groups/ for 5 minutes. Any edit to the catalogue must take effect
# immediately, so drop the cache whenever one of these models changes.
@receiver([post_save, post_delete], sender=Category)
@receiver([post_save, post_delete], sender=Subcategory)
@receiver([post_save, post_delete], sender=Brand)
@receiver([post_save, post_delete], sender=Product)
@receiver([post_save, post_delete], sender=ProductVariant)
@receiver([post_save, post_delete], sender=ProductImage)
@receiver([post_save, post_delete], sender=PriceTier)
@receiver([post_save, post_delete], sender=TagGroup)
@receiver([post_save, post_delete], sender=ProductTag)
def _clear_catalogue_cache_on_catalogue_change(sender, **kwargs):
    cache.clear()