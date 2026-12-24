import uuid
from django.contrib.auth.hashers import check_password, identify_hasher, make_password
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg, Q
from django.utils import timezone


class USER(models.Model):
    USER_TYPE_CHOICES = (
        ('customer', 'Customer'),
        ('seller', 'Seller'),
    )
    SELLER_STATUS_CHOICES = (
        ('pending', 'Pending Approval'),
        ('approved', 'Approved'),
        ('suspended', 'Suspended'),
    )

    name = models.CharField(max_length=100)
    email = models.EmailField(unique=True)
    mobile = models.BigIntegerField(unique=True)
    password = models.CharField(max_length=128)
    profile = models.ImageField(default='', blank=True, upload_to='profile/')
    usertype = models.CharField(
        max_length=20, choices=USER_TYPE_CHOICES, default='customer'
    )
    is_active = models.BooleanField(default=True)
    business_name = models.CharField(max_length=120, blank=True, default='')
    business_address = models.TextField(blank=True, default='')
    business_phone = models.CharField(max_length=20, blank=True, default='')
    seller_status = models.CharField(
        max_length=20, choices=SELLER_STATUS_CHOICES, default='approved'
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = 'User'
        verbose_name_plural = 'Users'
        indexes = [
            models.Index(fields=['usertype']),
            models.Index(fields=['seller_status']),
        ]

    def __str__(self):
        return f'{self.name} ({self.email})'

    def set_password(self, raw_password):
        self.password = make_password(raw_password)

    def check_password(self, raw_password):
        if not self.password:
            return False
        try:
            identify_hasher(self.password)
            return check_password(raw_password, self.password)
        except ValueError:
            # Reject legacy unhashed passwords after migration; safe fallback check disabled
            return False

    @property
    def is_seller(self):
        return (self.usertype or '').strip().lower() == 'seller'

    @property
    def is_customer(self):
        return (self.usertype or '').strip().lower() == 'customer'

    @property
    def is_seller_approved(self):
        return self.is_seller and self.seller_status == 'approved' and self.is_active

    @property
    def profile_url(self):
        if self.profile and getattr(self.profile, 'name', ''):
            try:
                return self.profile.url
            except ValueError:
                pass
        return '/static/images/person-1.png'

    @property
    def store_display_name(self):
        return self.business_name.strip() if self.business_name else self.name


class Product(models.Model):
    user = models.ForeignKey(USER, on_delete=models.CASCADE, related_name='products')
    category = (
        ('chair', 'Chair'),
        ('table', 'Table'),
        ('sofa', 'Sofa'),
        ('bed', 'Bed'),
        ('desk', 'Desk'),
        ('wardrobe', 'Wardrobe'),
        ('dining', 'Dining'),
        ('decor', 'Decor & Lighting'),
    )

    pcategory = models.CharField(max_length=30, choices=category)
    pname = models.CharField(max_length=120)
    pprice = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    pdesc = models.TextField()
    pimage = models.ImageField(default='', blank=True, upload_to='products/')
    stock = models.PositiveIntegerField(default=10)
    is_active = models.BooleanField(default=True)
    material = models.CharField(max_length=100, blank=True, default='')
    dimensions = models.CharField(max_length=100, blank=True, default='')
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [
            models.Index(fields=['pcategory']),
            models.Index(fields=['is_active']),
            models.Index(fields=['pprice']),
        ]

    def __str__(self):
        return self.pname

    @property
    def in_stock(self):
        return self.is_active and self.stock > 0

    @property
    def image_url(self):
        if self.pimage and getattr(self.pimage, 'name', ''):
            try:
                return self.pimage.url
            except ValueError:
                pass
        return '/static/images/product-1.png'

    @property
    def average_rating(self):
        avg = self.reviews.aggregate(avg=Avg('rating'))['avg']
        return round(avg, 1) if avg is not None else 0

    @property
    def review_count(self):
        return self.reviews.count()


class Wishlist(models.Model):
    user = models.ForeignKey(USER, on_delete=models.CASCADE, related_name='wishlist_items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='wishlisted_by')
    ttime = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-ttime']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'product'],
                name='unique_user_product_wishlist',
            )
        ]

    def __str__(self):
        return f'{self.user.name} - {self.product.pname}'


class cart(models.Model):
    user = models.ForeignKey(USER, on_delete=models.CASCADE, related_name='cart_items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='in_carts')
    ttime = models.DateTimeField(default=timezone.now)
    qty = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    price = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    payment = models.BooleanField(default=False)

    class Meta:
        verbose_name = 'Cart Item'
        verbose_name_plural = 'Cart Items'
        ordering = ['-ttime']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'product'],
                condition=Q(payment=False),
                name='unique_active_cart_item',
            )
        ]

    def __str__(self):
        return f'{self.user.name} - {self.product.pname} (x{self.qty})'

    @property
    def line_total(self):
        return self.product.pprice * self.qty


class Address(models.Model):
    user = models.ForeignKey(USER, on_delete=models.CASCADE, related_name='addresses')
    full_name = models.CharField(max_length=100)
    phone = models.CharField(max_length=20)
    address_line1 = models.CharField(max_length=255)
    address_line2 = models.CharField(max_length=255, blank=True, default='')
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    postal_code = models.CharField(max_length=20)
    country = models.CharField(max_length=80, default='India')
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name_plural = 'Addresses'
        ordering = ['-is_default', '-created_at']

    def __str__(self):
        return f'{self.full_name} - {self.city}, {self.state}'

    @property
    def formatted(self):
        parts = [self.address_line1]
        if self.address_line2:
            parts.append(self.address_line2)
        parts.append(f'{self.city}, {self.state} - {self.postal_code}')
        parts.append(self.country)
        return ', '.join(parts)


class Order(models.Model):
    STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('confirmed', 'Confirmed'),
        ('processing', 'Processing'),
        ('shipped', 'Shipped'),
        ('out_for_delivery', 'Out for Delivery'),
        ('delivered', 'Delivered'),
        ('cancelled', 'Cancelled'),
    )
    PAYMENT_METHOD_CHOICES = (
        ('cod', 'Cash on Delivery'),
        ('demo_online', 'Online Payment (Demo)'),
    )
    PAYMENT_STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('paid', 'Paid'),
        ('failed', 'Failed'),
        ('refunded', 'Refunded'),
    )

    VALID_TRANSITIONS = {
        'pending': ['confirmed', 'cancelled'],
        'confirmed': ['processing', 'shipped', 'cancelled'],
        'processing': ['shipped', 'cancelled'],
        'shipped': ['out_for_delivery', 'delivered'],
        'out_for_delivery': ['delivered'],
        'delivered': [],
        'cancelled': [],
    }

    STATUS_BADGE_MAP = {
        'pending': 'warning',
        'confirmed': 'info',
        'processing': 'primary',
        'shipped': 'primary',
        'out_for_delivery': 'info',
        'delivered': 'success',
        'cancelled': 'danger',
    }

    PAYMENT_BADGE_MAP = {
        'pending': 'warning',
        'paid': 'success',
        'failed': 'danger',
        'refunded': 'secondary',
    }

    order_number = models.CharField(max_length=32, unique=True, editable=False)
    user = models.ForeignKey(USER, on_delete=models.CASCADE, related_name='orders')

    # Customer & delivery snapshot
    delivery_name = models.CharField(max_length=100)
    delivery_phone = models.CharField(max_length=20)
    delivery_email = models.EmailField()
    delivery_address = models.TextField()
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    postal_code = models.CharField(max_length=20)
    country = models.CharField(max_length=80, default='India')
    order_notes = models.TextField(blank=True, default='')

    # Amounts (calculated server-side)
    subtotal = models.PositiveIntegerField(default=0)
    shipping_charge = models.PositiveIntegerField(default=0)
    grand_total = models.PositiveIntegerField(default=0)

    # Lifecycle
    status = models.CharField(max_length=25, choices=STATUS_CHOICES, default='pending')
    payment_method = models.CharField(max_length=25, choices=PAYMENT_METHOD_CHOICES)
    payment_status = models.CharField(
        max_length=20, choices=PAYMENT_STATUS_CHOICES, default='pending'
    )
    stock_reduced = models.BooleanField(default=False)

    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['order_number']),
            models.Index(fields=['status']),
            models.Index(fields=['payment_status']),
        ]

    def __str__(self):
        return f'Order {self.order_number} - {self.user.name}'

    def can_cancel(self):
        return self.status in ('pending', 'confirmed', 'processing')

    def can_transition_to(self, new_status):
        return new_status in self.VALID_TRANSITIONS.get(self.status, [])

    @property
    def allowed_next_statuses(self):
        return self.VALID_TRANSITIONS.get(self.status, [])

    @property
    def status_badge(self):
        return self.STATUS_BADGE_MAP.get(self.status, 'secondary')

    @property
    def payment_badge(self):
        return self.PAYMENT_BADGE_MAP.get(self.payment_status, 'secondary')

    @property
    def full_shipping_address(self):
        return f'{self.delivery_address}, {self.city}, {self.state} - {self.postal_code}, {self.country}'


class OrderItem(models.Model):
    ITEM_STATUS_CHOICES = Order.STATUS_CHOICES

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(
        Product, on_delete=models.SET_NULL, null=True, blank=True, related_name='order_items'
    )
    seller = models.ForeignKey(
        USER, on_delete=models.SET_NULL, null=True, blank=True, related_name='sold_items'
    )
    product_name = models.CharField(max_length=120)
    product_category = models.CharField(max_length=30, blank=True, default='')
    unit_price = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    qty = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    line_total = models.PositiveIntegerField()
    item_status = models.CharField(
        max_length=25, choices=ITEM_STATUS_CHOICES, default='pending'
    )

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f'{self.product_name} x{self.qty} ({self.order.order_number})'

    def can_transition_to(self, new_status):
        return new_status in Order.VALID_TRANSITIONS.get(self.item_status, [])


class Payment(models.Model):
    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name='payment_record')
    method = models.CharField(max_length=25, choices=Order.PAYMENT_METHOD_CHOICES)
    transaction_ref = models.CharField(max_length=64, unique=True, blank=True)
    amount = models.PositiveIntegerField()
    status = models.CharField(
        max_length=20, choices=Order.PAYMENT_STATUS_CHOICES, default='pending'
    )
    is_demo = models.BooleanField(default=False)
    notes = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.transaction_ref:
            prefix = 'DEMO' if self.is_demo else 'COD'
            self.transaction_ref = f'{prefix}-{uuid.uuid4().hex[:12].upper()}'
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.transaction_ref} ({self.get_status_display()})'


class Review(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='reviews')
    user = models.ForeignKey(USER, on_delete=models.CASCADE, related_name='reviews')
    order = models.ForeignKey(
        Order, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviews'
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    comment = models.TextField(max_length=1500)
    is_verified_purchase = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'product'],
                name='unique_user_product_review',
            )
        ]

    def __str__(self):
        return f'{self.product.pname} - {self.rating}/5 by {self.user.name}'


class Notification(models.Model):
    user = models.ForeignKey(USER, on_delete=models.CASCADE, related_name='notifications')
    order = models.ForeignKey(
        Order, on_delete=models.SET_NULL, null=True, blank=True, related_name='notifications'
    )
    title = models.CharField(max_length=150)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.user.name}: {self.title}'
