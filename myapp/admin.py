from django.contrib import admin
from .models import (
    Address,
    Notification,
    Order,
    OrderItem,
    Payment,
    Product,
    Review,
    USER,
    Wishlist,
    cart,
)


@admin.register(USER)
class USERAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'name',
        'email',
        'mobile',
        'usertype',
        'seller_status',
        'business_name',
        'is_active',
        'created_at',
    )
    list_filter = ('usertype', 'seller_status', 'is_active', 'created_at')
    search_fields = ('name', 'email', 'mobile', 'business_name')
    readonly_fields = ('password', 'created_at')
    actions = ['approve_sellers', 'suspend_sellers', 'activate_users', 'deactivate_users']

    @admin.action(description='Approve selected sellers')
    def approve_sellers(self, request, queryset):
        updated = queryset.filter(usertype='seller').update(seller_status='approved')
        self.message_user(request, f'{updated} seller(s) approved.')

    @admin.action(description='Suspend selected sellers')
    def suspend_sellers(self, request, queryset):
        updated = queryset.filter(usertype='seller').update(seller_status='suspended')
        self.message_user(request, f'{updated} seller(s) suspended.')

    @admin.action(description='Activate selected users')
    def activate_users(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(request, f'{updated} user(s) activated.')

    @admin.action(description='Deactivate selected users')
    def deactivate_users(self, request, queryset):
        updated = queryset.update(is_active=False)
        self.message_user(request, f'{updated} user(s) deactivated.')


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'pname',
        'pcategory',
        'pprice',
        'stock',
        'is_active',
        'user',
        'updated_at',
    )
    list_filter = ('pcategory', 'is_active', 'user')
    search_fields = ('pname', 'pdesc', 'material', 'user__name', 'user__email')
    list_editable = ('pprice', 'stock', 'is_active')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(Wishlist)
class WishlistAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'product', 'ttime')
    list_filter = ('ttime',)
    search_fields = ('user__name', 'user__email', 'product__pname')


@admin.register(cart)
class CartAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'product', 'qty', 'price', 'payment', 'ttime')
    list_filter = ('payment', 'ttime')
    search_fields = ('user__name', 'user__email', 'product__pname')


@admin.register(Address)
class AddressAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'full_name', 'city', 'state', 'postal_code', 'is_default')
    list_filter = ('state', 'country', 'is_default')
    search_fields = ('full_name', 'phone', 'city', 'postal_code', 'user__email')


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = (
        'product',
        'seller',
        'product_name',
        'product_category',
        'unit_price',
        'qty',
        'line_total',
    )


class PaymentInline(admin.StackedInline):
    model = Payment
    extra = 0
    readonly_fields = ('transaction_ref', 'method', 'amount', 'is_demo', 'created_at', 'updated_at')


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        'order_number',
        'user',
        'grand_total',
        'status',
        'payment_method',
        'payment_status',
        'stock_reduced',
        'created_at',
    )
    list_filter = ('status', 'payment_method', 'payment_status', 'created_at')
    search_fields = ('order_number', 'user__name', 'user__email', 'delivery_phone', 'city')
    readonly_fields = ('order_number', 'subtotal', 'shipping_charge', 'grand_total', 'created_at', 'updated_at')
    inlines = [OrderItemInline, PaymentInline]
    actions = ['mark_payment_paid']

    @admin.action(description='Mark payment as Paid (for delivered COD orders)')
    def mark_payment_paid(self, request, queryset):
        count = 0
        for order in queryset:
            order.payment_status = 'paid'
            order.save(update_fields=['payment_status'])
            Payment.objects.filter(order=order).update(status='paid')
            count += 1
        self.message_user(request, f'Marked {count} order(s) as Paid.')


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ('id', 'order', 'product_name', 'seller', 'unit_price', 'qty', 'line_total', 'item_status')
    list_filter = ('item_status', 'product_category')
    search_fields = ('order__order_number', 'product_name', 'seller__name')


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('transaction_ref', 'order', 'method', 'amount', 'status', 'is_demo', 'created_at')
    list_filter = ('method', 'status', 'is_demo', 'created_at')
    search_fields = ('transaction_ref', 'order__order_number', 'order__user__email')
    readonly_fields = ('transaction_ref', 'created_at', 'updated_at')


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ('id', 'product', 'user', 'rating', 'is_verified_purchase', 'created_at')
    list_filter = ('rating', 'is_verified_purchase', 'created_at')
    search_fields = ('product__pname', 'user__name', 'user__email', 'comment')


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'title', 'order', 'is_read', 'created_at')
    list_filter = ('is_read', 'created_at')
    search_fields = ('user__name', 'user__email', 'title', 'message')
